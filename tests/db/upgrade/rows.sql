-- Puts something into the tables that hold what people made, as the owner role,
-- in a database of any version from 0.0.1 on: an account, and a conversation
-- with a question in it.

INSERT INTO accounts (account_id, username, display_name, password_salt, password_hash)
  VALUES ('upgrade1', 'upgrade', 'Upgrade', 'made-up', '\x00');
INSERT INTO conversations (account_id, title) VALUES ('upgrade1', 'Kept across versions');
INSERT INTO messages (conversation_id, role, content)
  SELECT conversation_id, 'user', 'What was asked' FROM conversations WHERE account_id = 'upgrade1';
