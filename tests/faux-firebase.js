// faux Firebase : tout vit dans window.__S (documents), retards réglables
const W = window; W.__S = W.__S || { docs:{}, ls:[], lag:W.__LAG ?? 100, tx:W.__TX ?? 150, log:[] };
const S = W.__S, cl = x => x === undefined ? x : JSON.parse(JSON.stringify(x));
const wait = ms => new Promise(r => setTimeout(r, ms));
export const initializeApp = () => ({}), getAuth = () => ({}), getFirestore = () => ({});
export const onAuthStateChanged = (a, f) => setTimeout(() => f({ uid:"moi1", email:"a@b.c", displayName:"AP" }), 50);
export const doc = (db, c, id) => ({ c, id, p:c + "/" + id }), collection = (db, c) => ({ c });
export const query = (c, w) => ({ c:c.c, w }), where = (f, o, v) => ({ f, v });
export const serverTimestamp = () => 1;
const stamp = d => { if(d && d.updatedAt){ const m = d.updatedAt; d.updatedAt = { toMillis:() => m }; } return d; };
const snap = (id, d) => ({ id, exists:() => d !== undefined, data:() => stamp(cl(d)) });
const match = (q, d) => q.w.f === "members" ? (d.members || []).includes(q.w.v) : d[q.w.f] === q.w.v;
const inC = q => Object.keys(S.docs).filter(p => p.startsWith(q.c + "/") && match(q, S.docs[p]));
// 11.63 : comme les règles en ligne, une liste dont je ne suis pas membre est refusée ; S.horsLigne : réseau coupé
export const getDoc = async r => { await wait(50); const d = S.docs[r.p];
  if(S.horsLigne) throw Object.assign(new Error("hors ligne"), { code:"unavailable" });
  if(d && d.members && !d.members.includes("moi1")) throw Object.assign(new Error("refusé"), { code:"permission-denied" });
  return snap(r.id, S.docs[r.p]); };
export const getDocs = async q => { await wait(50); const a = inC(q).map(p => snap(p.split("/")[1], S.docs[p])); return { empty:!a.length, forEach:f => a.forEach(f) }; };
function emit(p, d, lag){ d = cl(d); setTimeout(() => S.ls.forEach(l => l(p, d)), lag ?? S.lag); }
S.put = (p, d, lag) => { d.updatedAt = Date.now(); S.docs[p] = cl(d); emit(p, d, lag); };
export const onSnapshot = (q, f) => {
  if(q.p){ const l = (p, d) => p === q.p && f({ metadata:{}, exists:() => d !== undefined, data:() => stamp(cl(d)) }); S.ls.push(l); setTimeout(() => l(q.p, S.docs[q.p]), S.lag); return () => {}; }
  const mk = a => ({ metadata:{}, docChanges:() => a, forEach:g => a.forEach(x => g(x.doc)) });
  const l = (p, d) => p.startsWith(q.c + "/") && match(q, d) && f(mk([{ type:"modified", doc:snap(p.split("/")[1], d) }]));
  S.ls.push(l); const init = inC(q).map(p => [p, cl(S.docs[p])]); setTimeout(() => f(mk(init.map(([p, d]) => ({ type:"added", doc:snap(p.split("/")[1], d) })))), S.lag); return () => {}; };
export const runTransaction = async (db, fn) => { await wait(S.tx / 2); const w = []; const r = await fn({ get:async r => snap(r.id, S.docs[r.p]), set:(r, d) => w.push([r.p, d]), update:(r, d) => { if(S.refus) throw Object.assign(new Error("refusé"), { code:"permission-denied" }); w.push([r.p, Object.assign(cl(S.docs[r.p]), d)]); }, delete:r => w.push([r.p]) }); 
  w.forEach(([p, d]) => { if(d){ d.updatedAt = Date.now(); S.docs[p] = cl(d); S.log.push([Math.round(performance.now()), "ecrit", p]); emit(p, d); } else delete S.docs[p]; }); await wait(S.tx / 2); return r; };
export const setDoc = async (r, d) => S.put(r.p, d), deleteDoc = async r => { delete S.docs[r.p]; };
export const signOut = async () => {};
