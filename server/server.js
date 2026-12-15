// Relais WebSocket de Phantom Velocity (mode online).
// Un salon = un code. L'hôte (id 0) et jusqu'à 3 invités (ids 1 à 3).
// Le serveur ne comprend pas le contenu des messages : il les transmet.
const http = require('http');
const { WebSocketServer } = require('ws');

const PORT = process.env.PORT || 8080;
const MAX_GUESTS = 3;
const MAX_MSG_PER_SEC = 150;
const rooms = new Map(); // code -> { host: ws, guests: Map<id, ws> }

const server = http.createServer((req, res) => {
  if (req.url === '/healthz') { res.writeHead(200); return res.end('ok'); }
  res.writeHead(200, { 'content-type': 'text/plain; charset=utf-8' });
  res.end('Phantom Velocity relay — ' + rooms.size + ' salon(s)\n');
});
const wss = new WebSocketServer({ server, maxPayload: 64 * 1024 });

const tx = (ws, o) => { if (ws && ws.readyState === 1) { try { ws.send(JSON.stringify(o)); } catch (e) {} } };
const cleanCode = c => String(c || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8);

function leave(ws) {
  const room = rooms.get(ws.code);
  if (!room) return;
  if (ws.role === 'host' && room.host === ws) {
    for (const g of room.guests.values()) { tx(g, { op: 'bye' }); try { g.close(); } catch (e) {} }
    rooms.delete(ws.code);
  } else if (ws.role === 'guest' && room.guests.get(ws.gid) === ws) {
    room.guests.delete(ws.gid);
    tx(room.host, { op: 'out', id: ws.gid });
  }
}

wss.on('connection', ws => {
  ws.isAlive = true; ws.role = null; ws.code = null; ws.win = 0; ws.winT = Date.now();
  ws.on('pong', () => { ws.isAlive = true; });
  ws.on('message', raw => {
    const now = Date.now();
    if (now - ws.winT > 1000) { ws.winT = now; ws.win = 0; }
    if (++ws.win > MAX_MSG_PER_SEC) return;
    let m; try { m = JSON.parse(raw); } catch (e) { return; }
    if (!m || typeof m.op !== 'string') return;
    ws.isAlive = true;
    if (m.op === 'ping') return tx(ws, { op: 'pong' });
    if (m.op === 'host' && !ws.role) {
      const code = cleanCode(m.code);
      if (code.length < 4) return tx(ws, { op: 'err', msg: 'Code invalide' });
      if (rooms.has(code)) return tx(ws, { op: 'err', msg: 'Code déjà utilisé, recommence' });
      ws.role = 'host'; ws.code = code; ws.gid = 0;
      rooms.set(code, { host: ws, guests: new Map() });
      return tx(ws, { op: 'ok', id: 0 });
    }
    if (m.op === 'join' && !ws.role) {
      const code = cleanCode(m.code), room = rooms.get(code);
      if (!room) return tx(ws, { op: 'err', msg: 'Salon introuvable' });
      if (room.guests.size >= MAX_GUESTS) return tx(ws, { op: 'err', msg: 'Salle pleine' });
      let id = 1; while (room.guests.has(id)) id++;
      ws.role = 'guest'; ws.code = code; ws.gid = id;
      room.guests.set(id, ws);
      tx(ws, { op: 'ok', id });
      return tx(room.host, { op: 'in', id });
    }
    if (m.op === 'd' && ws.role && typeof m.p === 'string') {
      const room = rooms.get(ws.code);
      if (!room) return;
      if (ws.role === 'host') {
        if (m.to != null) tx(room.guests.get(+m.to), { op: 'd', p: m.p });
        else for (const g of room.guests.values()) tx(g, { op: 'd', p: m.p });
      } else tx(room.host, { op: 'd', id: ws.gid, p: m.p });
    }
  });
  ws.on('close', () => leave(ws));
  ws.on('error', () => {});
});

setInterval(() => {
  for (const ws of wss.clients) {
    if (!ws.isAlive) { try { ws.terminate(); } catch (e) {} continue; }
    ws.isAlive = false; try { ws.ping(); } catch (e) {}
  }
}, 20000);

server.listen(PORT, () => console.log('relay on', PORT));
