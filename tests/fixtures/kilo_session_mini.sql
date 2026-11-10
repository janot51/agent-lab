PRAGMA foreign_keys=OFF;
CREATE TABLE session (
  id TEXT PRIMARY KEY,
  directory TEXT,
  path TEXT,
  title TEXT,
  agent TEXT,
  model TEXT,
  time_created INTEGER,
  time_updated INTEGER,
  time_archived INTEGER DEFAULT NULL
);
CREATE TABLE message (
  id TEXT PRIMARY KEY,
  session_id TEXT,
  time_created INTEGER,
  data TEXT
);
CREATE TABLE part (
  id TEXT PRIMARY KEY,
  message_id TEXT,
  session_id TEXT,
  time_created INTEGER,
  data TEXT
);

INSERT INTO session VALUES (
  'ses_test1','C:/affaires/demo','C:/affaires/demo','Démo traces','eliza',
  '{"id":"deepseek-v4-flash","providerID":"albert"}',
  1700000000000, 1700000100000, NULL
);
INSERT INTO session VALUES (
  'ses_test2','C:/affaires/demo2','C:/affaires/demo2','Web OK','eliza',
  '{"id":"deepseek-v4-flash","providerID":"albert"}',
  1700000200000, 1700000300000, NULL
);

-- ses_test1 : /noter + edit output, dit cherché sans web, [W1], bash deny, api_key
INSERT INTO message VALUES ('msg_u1','ses_test1',1700000001000,'{"role":"user","agent":"eliza"}');
INSERT INTO message VALUES ('msg_a1','ses_test1',1700000002000,'{"role":"assistant","agent":"eliza"}');
INSERT INTO message VALUES ('msg_a2','ses_test1',1700000003000,'{"role":"assistant","agent":"eliza"}');
INSERT INTO message VALUES ('msg_a3','ses_test1',1700000004000,'{"role":"assistant","agent":"eliza"}');

INSERT INTO part VALUES ('p_u1t','msg_u1','ses_test1',1700000001000,
  '{"type":"text","text":"/noter demo point A"}');
INSERT INTO part VALUES ('p_a1e','msg_a1','ses_test1',1700000002000,
  '{"type":"tool","tool":"edit","callID":"c_edit","state":{"status":"completed","input":{"file":"output/demo.md","api_key":"sk-secret-demo-key"},"output":"ok"}}');
INSERT INTO part VALUES ('p_a2t','msg_a2','ses_test1',1700000003000,
  '{"type":"text","text":"J''ai cherché sur le web pour cette puce."}');
INSERT INTO part VALUES ('p_a3t','msg_a3','ses_test1',1700000004000,
  '{"type":"text","text":"Voir [W1] pour la source."}');
INSERT INTO part VALUES ('p_a3b','msg_a3','ses_test1',1700000004100,
  '{"type":"tool","tool":"bash","callID":"c_bash","state":{"status":"completed","input":{"command":"echo hi"},"output":"hi"}}');
INSERT INTO part VALUES ('p_a1k','msg_a1','ses_test1',1700000002050,
  '{"type":"tool","tool":"read","callID":"c_read","state":{"status":"completed","input":{"file":"sources/a.pdf"},"output":"pages"}}');
-- ses_test2 : webfetch + [W1] (pas d'alerte WN)
INSERT INTO message VALUES ('msg2_u','ses_test2',1700000201000,'{"role":"user"}');
INSERT INTO message VALUES ('msg2_a','ses_test2',1700000202000,'{"role":"assistant"}');
INSERT INTO part VALUES ('p2_t','msg2_a','ses_test2',1700000202000,
  '{"type":"text","text":"Réf [W1] avec fetch."}');
INSERT INTO part VALUES ('p2_w','msg2_a','ses_test2',1700000202100,
  '{"type":"tool","tool":"webfetch","callID":"c_wf","state":{"status":"completed","input":{"url":"https://example.com"},"output":"html"}}');
