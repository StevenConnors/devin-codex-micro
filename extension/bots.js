'use strict';

function isBotPath(path) {
  return typeof path === 'string' &&
    /^\/bots\/(?:chats\/)?[A-Za-z0-9_-]{1,128}$/.test(path) &&
    !/^\/bots\/(?:all|new|templates|outcomes|goals|chats|not-found)$/.test(path);
}

function sessionId(id) {
  const value = decodeURIComponent(id);
  if (!/^(?:[0-9a-f]{32}|acp\/devin-cli\/[a-zA-Z0-9_-]{1,128})$/.test(value))
    throw Error('Unsupported session');
  return value;
}

function desktopView(snapshot) {
  const session = snapshot.session?.startsWith('/sessions/') ? sessionId(snapshot.session.slice(10)) : undefined;
  if (!snapshot.bots) return {bots: false, session};
  const rows = snapshot.rows.slice(0, 6).map(({id, title, selected}) => {
    if (!isBotPath(id)) throw Error('Unsupported bot');
    return {id, title: Array.from(title).slice(0, 72).join(''), state: 'bot', selected: selected === true};
  });
  return {bots: true, session, rows};
}

function togglePath(view, selected) {
  if (!view.bots) return '/bots';
  const id = view.session || selected;
  return id ? `/sessions/${encodeURIComponent(sessionId(id))}` : '/';
}

module.exports = {desktopView, isBotPath, sessionId, togglePath};
