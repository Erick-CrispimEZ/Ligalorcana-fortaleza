// Login com Google, vínculo conta <-> jogador e tintas registradas pelos jogadores (Firebase).
// O index.html expõe window.LF (estado e render); este módulo preenche LF.C e define window.FB.
const V = '10.12.2';
const cfg = window.FIREBASE_CONFIG;
const LF = window.LF;

if (cfg && LF) {
  try {
    await iniciar();
  } catch (err) {
    console.error('Firebase não iniciou', err);
    LF.C.ativo = false;
    LF.render();
  }
}

async function iniciar() {
  const base = `https://www.gstatic.com/firebasejs/${V}/`;
  const [{ initializeApp }, A, F] = await Promise.all([
    import(base + 'firebase-app.js'),
    import(base + 'firebase-auth.js'),
    import(base + 'firebase-firestore.js'),
  ]);
  const app = initializeApp(cfg);
  const auth = A.getAuth(app);
  const db = F.getFirestore(app);
  const C = LF.C;
  C.ativo = true;

  // Tintas e vínculos são públicos: todo mundo lê.
  F.onSnapshot(F.collection(db, 'tintas'), snap => {
    C.remoto.clear();
    for (const d of snap.docs) {
      const j = d.data().j || {};
      for (const [p, x] of Object.entries(j)) {
        if (x && Array.isArray(x.t) && x.t.length) C.remoto.set(d.id + '-' + p, { t: x.t, a: String(x.a || '') });
      }
    }
    LF.render();
  }, err => console.warn('tintas', err));

  F.onSnapshot(F.collection(db, 'jogadores'), snap => {
    C.vinculos = {};
    for (const d of snap.docs) C.vinculos[d.id] = d.data().uid;
    LF.render();
  }, err => console.warn('jogadores', err));

  let paraPedido = null, paraAdmin = null;
  A.onAuthStateChanged(auth, user => {
    paraPedido?.(); paraAdmin?.(); paraPedido = paraAdmin = null;
    C.admin = false; C.pedidos = []; C.pedido = null;
    C.user = user ? { uid: user.uid, nome: user.displayName || '', email: user.email || '' } : null;
    C.carregando = !!user;
    LF.render();
    if (!user) return;
    paraPedido = F.onSnapshot(F.doc(db, 'pedidos', user.uid), s => {
      C.pedido = s.exists() ? s.data() : null;
      C.carregando = false;
      LF.render();
    }, () => { C.carregando = false; LF.render(); });
    // Só o admin consegue listar os pedidos; para os outros a regra recusa.
    paraAdmin = F.onSnapshot(F.collection(db, 'pedidos'), s => {
      C.admin = true;
      C.pedidos = s.docs.map(d => ({ uid: d.id, ...d.data() }));
      LF.render();
    }, () => { C.admin = false; LF.render(); });
  });

  const ok = msg => LF.aviso(msg);
  const falha = err => { console.error(err); LF.aviso('Não deu certo: ' + (err?.code || err?.message || 'erro')); };

  window.FB = {
    async entrar() {
      try { await A.signInWithPopup(auth, new A.GoogleAuthProvider()); }
      catch (err) { if (err?.code !== 'auth/popup-closed-by-user') falha(err); }
    },
    async sair() { await A.signOut(auth); location.hash = '#central'; },
    async pedir(p, nome) {
      const u = auth.currentUser; if (!u) return;
      try {
        const ref = F.doc(db, 'pedidos', u.uid);
        if (C.pedido) await F.deleteDoc(ref);
        await F.setDoc(ref, { p, nome, googleNome: u.displayName || '', email: u.email || '', status: 'pendente', criado: F.serverTimestamp() });
        ok('Pedido enviado.');
      } catch (err) { falha(err); }
    },
    async cancelar() {
      const u = auth.currentUser; if (!u) return;
      try { await F.deleteDoc(F.doc(db, 'pedidos', u.uid)); ok('Pedido cancelado.'); } catch (err) { falha(err); }
    },
    async aprovar(uid) {
      const x = C.pedidos.find(q => q.uid === uid); if (!x) return;
      try {
        const b = F.writeBatch(db);
        b.update(F.doc(db, 'pedidos', uid), { status: 'aprovado' });
        b.set(F.doc(db, 'contas', uid), { p: x.p });
        b.set(F.doc(db, 'jogadores', String(x.p)), { uid, nome: x.nome || '' });
        await b.commit(); ok('Vínculo aprovado.');
      } catch (err) { falha(err); }
    },
    async recusar(uid) {
      try { await F.updateDoc(F.doc(db, 'pedidos', uid), { status: 'recusado' }); ok('Pedido recusado.'); } catch (err) { falha(err); }
    },
    async desvincular(uid) {
      const x = C.pedidos.find(q => q.uid === uid); if (!x) return;
      try {
        const b = F.writeBatch(db);
        b.update(F.doc(db, 'pedidos', uid), { status: 'removido' });
        b.delete(F.doc(db, 'contas', uid));
        if (C.vinculos[String(x.p)] === uid) b.delete(F.doc(db, 'jogadores', String(x.p)));
        await b.commit(); ok('Vínculo removido.');
      } catch (err) { falha(err); }
    },
    async salvarTinta(e, p, t, a) {
      const ref = F.doc(db, 'tintas', String(e));
      if (t.length) {
        await F.setDoc(ref, { j: { [String(p)]: { t, a: a || '', em: F.serverTimestamp() } } }, { merge: true });
      } else {
        await F.updateDoc(ref, new F.FieldPath('j', String(p)), F.deleteField());
      }
    },
  };
  LF.render();
}
