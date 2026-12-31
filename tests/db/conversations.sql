-- Tests of conversations, messages and files, as the owner role, in one
-- transaction that is rolled back. Expects a freshly built and seeded schema
-- with self sign-up open. No file is written to disk; only records are made.

BEGIN;
\ir helpers.sql

-- The ids of the messages a conversation shows, in order, as P_NAME sees them.
CREATE FUNCTION pg_temp.path(p_name text, p_conversation_id bigint) RETURNS bigint[]
LANGUAGE sql AS $$
  SELECT array_agg(r.message_id ORDER BY r.n)
  FROM messages(pg_temp.t(p_name), p_conversation_id)
    WITH ORDINALITY AS r(message_id, parent_id, role, content, reasoning, model_id, model_name,
                         connection_name, prompt_tokens, completion_tokens, state, error, created_at,
                         version, versions, files, version_ids, n)
$$;

SELECT sign_up_password('alex', NULL, 'salt-alex', pg_temp.pw('alex'), pg_temp.t('alex'), '1 hour', '1 day') AS alex_id \gset
SELECT sign_up_password('sam', NULL, 'salt-sam', pg_temp.pw('sam'), pg_temp.t('sam'), '1 hour', '1 day') AS sam_id \gset
SELECT admin_create_connection(pg_temp.t('alex'), 'pi', 'http://pi.example.lan:8080/v1', NULL, NULL, pg_temp.fp(NULL), 60, 300) AS pi \gset
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL, '[{"name": "qwen3-4b", "chat": true}, {"name": "gone"}]');
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL, '[{"name": "qwen3-4b", "chat": true}]');
SELECT model_id AS qwen FROM connection_models(pg_temp.t('alex'), :pi) WHERE name = 'qwen3-4b' \gset
SELECT model_id AS gone FROM connection_models(pg_temp.t('alex'), :pi) WHERE name = 'gone' \gset
SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box.example.lan', 'ollama', NULL, pg_temp.fp(NULL), 60, 300) AS box \gset
SELECT record_check(pg_temp.t('alex'), :box, NULL, NULL, '[{"name": "llama3"}]');
SELECT model_id AS llama FROM connection_models(pg_temp.t('alex'), :box) WHERE name = 'llama3' \gset

-- Conversations -------------------------------------------------------------

SELECT create_conversation(pg_temp.t('alex'), '  Trip plan  ', :qwen) AS trip \gset
SELECT pg_temp.ok('a person starts a conversation, its title trimmed',
  (SELECT title FROM conversation(pg_temp.t('alex'), :trip)) = 'Trip plan');
SELECT pg_temp.ok('  with its model and that model''s connection',
  (SELECT model_name = 'qwen3-4b' AND connection_name = 'pi' FROM conversation(pg_temp.t('alex'), :trip)));
SELECT pg_temp.ok('  and no messages yet',
  NOT EXISTS (SELECT 1 FROM messages(pg_temp.t('alex'), :trip)));
SELECT create_conversation(pg_temp.t('alex'), '', NULL) AS untitled \gset
SELECT pg_temp.ok('a conversation can start with no title and no model',
  (SELECT title = '' AND model_id IS NULL FROM conversation(pg_temp.t('alex'), :untitled)));
SELECT pg_temp.refused('a title of 201 characters',
  $$SELECT create_conversation(pg_temp.t('alex'), repeat('t', 201), NULL)$$, 'title_invalid');
SELECT pg_temp.refused('a title with a line break',
  $$SELECT create_conversation(pg_temp.t('alex'), E'a\nb', NULL)$$, 'title_invalid');
SELECT pg_temp.refused('a model the last check did not find',
  format('SELECT create_conversation(pg_temp.t(%L), %L, %s)', 'alex', 'x', :gone), 'model_unavailable');
SELECT pg_temp.refused('a model that does not exist',
  $$SELECT create_conversation(pg_temp.t('alex'), 'x', -1)$$, 'no_such_model');
UPDATE conversations SET updated_at = now() - interval '1 hour' WHERE conversation_id = :untitled;
SELECT pg_temp.ok('a person''s conversations are listed, the most recently changed first',
  (SELECT array_agg(conversation_id) FROM conversations(pg_temp.t('alex'))) = ARRAY[:trip, :untitled]::bigint[]);
SELECT pg_temp.ok('another person sees none of them',
  NOT EXISTS (SELECT 1 FROM conversations(pg_temp.t('sam'))));
SELECT pg_temp.refused('  cannot open one',
  format('SELECT conversation(pg_temp.t(%L), %s)', 'sam', :trip), 'no_such_conversation');
SELECT pg_temp.refused('  or read its messages',
  format('SELECT messages(pg_temp.t(%L), %s)', 'sam', :trip), 'no_such_conversation');
SELECT pg_temp.refused('  or rename it',
  format('SELECT rename_conversation(pg_temp.t(%L), %s, %L)', 'sam', :trip, 'x'), 'no_such_conversation');
SELECT pg_temp.refused('  or add to it',
  format('SELECT add_user_message(pg_temp.t(%L), %s, NULL, %L, NULL)', 'sam', :trip, 'hi'), 'no_such_conversation');
SELECT pg_temp.refused('  or delete it',
  format('SELECT delete_conversation(pg_temp.t(%L), %s)', 'sam', :trip), 'no_such_conversation');
SELECT pg_temp.refused('the admin cannot open another person''s conversation either',
  format('SELECT conversation(pg_temp.t(%L), %s)', 'alex',
         create_conversation(pg_temp.t('sam'), 'Sam''s', NULL)), 'no_such_conversation');

SELECT rename_conversation(pg_temp.t('alex'), :trip, ' Trip to Lisbon ');
SELECT pg_temp.ok('a person renames their conversation',
  (SELECT title FROM conversation(pg_temp.t('alex'), :trip)) = 'Trip to Lisbon');
SELECT set_conversation_settings(pg_temp.t('alex'), :trip, 'Answer briefly.', 512);
SELECT pg_temp.ok('sets its system prompt and output limit',
  (SELECT system_prompt = 'Answer briefly.' AND output_limit = 512 FROM conversation(pg_temp.t('alex'), :trip)));
SELECT pg_temp.refused('an output limit of 0',
  format('SELECT set_conversation_settings(pg_temp.t(%L), %s, %L, 0)', 'alex', :trip, ''), 'output_limit_invalid');
SELECT pg_temp.refused('no system prompt',
  format('SELECT set_conversation_settings(pg_temp.t(%L), %s, NULL, NULL)', 'alex', :trip), 'system_prompt_invalid');
SELECT set_conversation_settings(pg_temp.t('alex'), :trip, 'Answer briefly.', NULL);
SELECT pg_temp.ok('an output limit of NULL leaves it to the server',
  (SELECT output_limit IS NULL FROM conversation(pg_temp.t('alex'), :trip)));

-- Messages and their versions -------------------------------------------------

SELECT add_user_message(pg_temp.t('alex'), :trip, NULL, 'Plan a trip', NULL) AS u1 \gset
SELECT pg_temp.ok('a person''s first message opens the conversation, and is shown',
  pg_temp.path('alex', :trip) = ARRAY[:u1]::bigint[]);
SELECT add_reply(pg_temp.t('alex'), :trip, :u1, :qwen, NULL, 'Here is a plan', 'Thinking.', 'complete', NULL, 12, 34) AS r1 \gset
SELECT pg_temp.ok('a reply keeps its model''s and connection''s names, its reasoning and its counts',
  (SELECT model_name = 'qwen3-4b' AND connection_name = 'pi' AND reasoning = 'Thinking.'
          AND prompt_tokens = 12 AND completion_tokens = 34 AND state = 'complete'
   FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :r1));
SELECT pg_temp.refused('a reply that follows a reply',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :r1, :qwen, 'x', 'complete'), 'parent_invalid');
SELECT pg_temp.refused('a person''s message that follows a person''s message',
  format('SELECT add_user_message(pg_temp.t(%L), %s, %s, %L, NULL)', 'alex', :trip, :u1, 'x'), 'parent_invalid');
SELECT pg_temp.refused('a reply that opens a conversation',
  format('SELECT add_reply(pg_temp.t(%L), %s, NULL, %s, NULL, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :qwen, 'x', 'complete'), 'parent_invalid');
SELECT pg_temp.refused('a message that follows one in another conversation',
  format('SELECT add_user_message(pg_temp.t(%L), %s, %s, %L, NULL)', 'alex', :untitled, :r1, 'x'), 'parent_invalid');
SELECT pg_temp.refused('a message with no text and no file',
  format('SELECT add_user_message(pg_temp.t(%L), %s, %s, %L, NULL)', 'alex', :trip, :r1, '  '), 'message_empty');

SELECT add_user_message(pg_temp.t('alex'), :trip, :r1, 'Make it cheaper', NULL) AS u2 \gset
SELECT add_reply(pg_temp.t('alex'), :trip, :u2, :qwen, NULL, 'A cheaper plan', NULL, 'complete', NULL, NULL, NULL) AS r2 \gset
SELECT add_reply(pg_temp.t('alex'), :trip, :u2, :llama, NULL, 'Another cheaper plan', NULL, 'complete', NULL, NULL, NULL) AS r2b \gset
SELECT pg_temp.ok('regenerating adds another reply, which the conversation shows',
  pg_temp.path('alex', :trip) = ARRAY[:u1, :r1, :u2, :r2b]::bigint[]);
SELECT pg_temp.ok('  as the second of two, here from another model',
  (SELECT version = 2 AND versions = 2 AND model_name = 'llama3' AND connection_name = 'box'
   FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :r2b));
SELECT add_user_message(pg_temp.t('alex'), :trip, :r1, 'Make it longer', NULL) AS u2b \gset
SELECT pg_temp.ok('editing a message adds another in its place, which the conversation shows',
  pg_temp.path('alex', :trip) = ARRAY[:u1, :r1, :u2b]::bigint[]);
SELECT pg_temp.ok('  as the second of two',
  (SELECT version = 2 AND versions = 2 FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :u2b));
SELECT choose_version(pg_temp.t('alex'), :u2);
SELECT pg_temp.ok('choosing an earlier version shows it, with the newest reply below it',
  pg_temp.path('alex', :trip) = ARRAY[:u1, :r1, :u2, :r2b]::bigint[]);
SELECT pg_temp.ok('  as the first of two',
  (SELECT version = 1 AND versions = 2 FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :u2));
SELECT pg_temp.ok('  each message with the ids of every version in its place, in order',
  (SELECT array_agg(version_ids::text ORDER BY message_id) FROM messages(pg_temp.t('alex'), :trip))
  = ARRAY[ARRAY[:u1]::text, ARRAY[:r1]::text, ARRAY[:u2, :u2b]::text, ARRAY[:r2, :r2b]::text]);
SELECT choose_version(pg_temp.t('alex'), :r2);
SELECT pg_temp.ok('choosing an earlier reply shows it',
  pg_temp.path('alex', :trip) = ARRAY[:u1, :r1, :u2, :r2]::bigint[]);
SELECT add_user_message(pg_temp.t('alex'), :trip, NULL, 'Plan a different trip', NULL) AS u1b \gset
SELECT pg_temp.ok('editing the first message adds another first message',
  pg_temp.path('alex', :trip) = ARRAY[:u1b]::bigint[]
  AND (SELECT version = 2 AND versions = 2 FROM messages(pg_temp.t('alex'), :trip)));
SELECT choose_version(pg_temp.t('alex'), :u1);
SELECT pg_temp.ok('  and choosing the first one again shows the newest below it at each step',
  pg_temp.path('alex', :trip) = ARRAY[:u1, :r1, :u2b]::bigint[]);
SELECT pg_temp.ok('nothing was deleted along the way',
  (SELECT count(*) FROM messages WHERE conversation_id = :trip) = 7);
SELECT pg_temp.refused('another person cannot choose a version',
  format('SELECT choose_version(pg_temp.t(%L), %s)', 'sam', :u2), 'no_such_message');

-- Replies that stopped or failed, and imported ones ----------------------------

SELECT add_reply(pg_temp.t('alex'), :trip, :u2b, :qwen, NULL, 'Half a pl', NULL, 'stopped', NULL, NULL, NULL) AS stopped \gset
SELECT pg_temp.ok('a reply stopped partway is kept as stopped',
  (SELECT state = 'stopped' AND content = 'Half a pl' FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :stopped));
SELECT add_reply(pg_temp.t('alex'), :trip, :u2b, :qwen, NULL, NULL, NULL, 'failed', 'unreachable', NULL, NULL) AS failed \gset
SELECT pg_temp.ok('a failed reply keeps its error',
  (SELECT state = 'failed' AND error = 'unreachable' AND content = '' FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :failed));
SELECT pg_temp.refused('a failed reply with no error',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, NULL, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :u2b, :qwen, 'failed'), 'error_invalid');
SELECT pg_temp.refused('a complete reply with an error',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, %L, NULL, %L, %L, NULL, NULL)', 'alex', :trip, :u2b, :qwen, 'x', 'complete', 'oops'), 'error_invalid');
SELECT pg_temp.refused('a state that does not exist',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :u2b, :qwen, 'x', 'streaming'), 'state_invalid');
SELECT pg_temp.refused('no state',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, %L, NULL, NULL, NULL, NULL, NULL)', 'alex', :trip, :u2b, :qwen, 'x'), 'state_invalid');
SELECT pg_temp.refused('a negative token count',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, %s, NULL, %L, NULL, %L, NULL, -1, 5)', 'alex', :trip, :u2b, :qwen, 'x', 'complete'), 'tokens_invalid');
SELECT pg_temp.refused('a reply that names no model',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, NULL, NULL, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :u2b, 'x', 'complete'), 'model_name_invalid');
SELECT pg_temp.refused('a model id that does not exist',
  format('SELECT add_reply(pg_temp.t(%L), %s, %s, -1, NULL, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :trip, :u2b, 'x', 'complete'), 'no_such_model');
SELECT add_reply(pg_temp.t('alex'), :trip, :u2b, NULL, 'old-model', 'An imported reply', NULL, 'complete', NULL, NULL, NULL) AS imported \gset
SELECT pg_temp.ok('a reply with no model id keeps the model name given, as an imported one would',
  (SELECT model_id IS NULL AND model_name = 'old-model' AND connection_name IS NULL
   FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :imported));

-- Replies being written ---------------------------------------------------------

SELECT sign_in_password('alex', pg_temp.pw('alex'), pg_temp.t('alex-phone'), '1 hour', '1 day');
SELECT create_conversation(pg_temp.t('alex'), 'Pending', :qwen) AS pending_chat \gset
SELECT add_user_message(pg_temp.t('alex-phone'), :pending_chat, NULL, 'Write slowly', NULL) AS pu \gset
SELECT start_reply(pg_temp.t('alex-phone'), :pending_chat, :pu, :qwen) AS p1 \gset
SELECT pg_temp.ok('a reply started is recorded with its model''s and connection''s names, and is not a message yet',
  (SELECT parent_id = :pu AND model_name = 'qwen3-4b' AND connection_name = 'pi' FROM pending_replies WHERE pending_id = :p1)
  AND pg_temp.path('alex', :pending_chat) = ARRAY[:pu]::bigint[]);
SELECT sign_out(pg_temp.t('alex-phone'));
SELECT pg_temp.refused('another session''s token hash does not finish it',
  format('SELECT finish_reply(pg_temp.t(%L), %s, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :p1, 'x', 'complete'), 'no_such_reply');
SELECT pg_temp.refused('a reply finished in a state that does not exist is refused, and stays recorded',
  format('SELECT finish_reply(pg_temp.t(%L), %s, %L, NULL, %L, NULL, NULL, NULL)', 'alex-phone', :p1, 'x', 'streaming'), 'state_invalid');
SELECT finish_reply(pg_temp.t('alex-phone'), :p1, 'Slowly written', 'Hm.', 'complete', NULL, 3, 4) AS f1 \gset
SELECT pg_temp.ok('the session that started a reply finishes it after signing out, and the conversation shows it',
  pg_temp.path('alex', :pending_chat) = ARRAY[:pu, :f1]::bigint[]
  AND (SELECT content = 'Slowly written' AND reasoning = 'Hm.' AND model_id = :qwen AND model_name = 'qwen3-4b'
              AND connection_name = 'pi' AND prompt_tokens = 3 AND completion_tokens = 4 AND state = 'complete'
       FROM messages(pg_temp.t('alex'), :pending_chat) WHERE message_id = :f1));
SELECT pg_temp.refused('  once',
  format('SELECT finish_reply(pg_temp.t(%L), %s, %L, NULL, %L, NULL, NULL, NULL)', 'alex-phone', :p1, 'x', 'complete'), 'no_such_reply');
SELECT pg_temp.refused('a reply cannot start after a reply',
  format('SELECT start_reply(pg_temp.t(%L), %s, %s, %s)', 'alex', :pending_chat, :f1, :qwen), 'parent_invalid');
SELECT pg_temp.refused('  nor after a message of another conversation',
  format('SELECT start_reply(pg_temp.t(%L), %s, %s, %s)', 'alex', :pending_chat, :u1, :qwen), 'parent_invalid');
SELECT pg_temp.refused('  nor without a model',
  format('SELECT start_reply(pg_temp.t(%L), %s, %s, -1)', 'alex', :pending_chat, :pu), 'no_such_model');
SELECT pg_temp.refused('  nor in another person''s conversation',
  format('SELECT start_reply(pg_temp.t(%L), %s, %s, %s)', 'sam', :pending_chat, :pu, :qwen), 'no_such_conversation');
SELECT pg_temp.refused('  nor through a session that has ended',
  format('SELECT start_reply(pg_temp.t(%L), %s, %s, %s)', 'alex-phone', :pending_chat, :pu, :qwen), 'session_invalid');
SELECT admin_create_connection(pg_temp.t('alex'), 'spare', 'http://spare.example.lan/v1', 'openai', NULL, pg_temp.fp(NULL), 60, 300) AS spare \gset
SELECT record_check(pg_temp.t('alex'), :spare, 'openai', NULL, '[{"name": "spare-model"}]');
SELECT model_id AS spare_model FROM connection_models(pg_temp.t('alex'), :spare) WHERE name = 'spare-model' \gset
SELECT start_reply(pg_temp.t('alex'), :pending_chat, :pu, :spare_model) AS p2 \gset
SELECT delete_model(pg_temp.t('alex'), :spare_model);
SELECT finish_reply(pg_temp.t('alex'), :p2, 'Written by a model removed since', NULL, 'stopped', NULL, NULL, NULL) AS f2 \gset
SELECT pg_temp.ok('a reply whose model is removed while it is written keeps the names it started with',
  (SELECT model_id IS NULL AND model_name = 'spare-model' AND connection_name = 'spare' AND state = 'stopped'
   FROM messages(pg_temp.t('alex'), :pending_chat) WHERE message_id = :f2));
SELECT start_reply(pg_temp.t('alex'), :pending_chat, :pu, :qwen) AS p3 \gset
SELECT start_reply(pg_temp.t('alex'), :pending_chat, :pu, :qwen) AS p4 \gset
SELECT delete_conversation(pg_temp.t('alex'), :pending_chat);
SELECT pg_temp.refused('a reply whose conversation is deleted while it is written is not added',
  format('SELECT finish_reply(pg_temp.t(%L), %s, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :p3, 'x', 'complete'), 'no_such_reply');
SELECT create_conversation(pg_temp.t('alex'), 'Pending again', :qwen) AS pending_chat \gset
SELECT add_user_message(pg_temp.t('alex'), :pending_chat, NULL, 'Again', NULL) AS pu \gset
SELECT start_reply(pg_temp.t('alex'), :pending_chat, :pu, :qwen) AS p5 \gset
SELECT start_reply(pg_temp.t('alex'), :pending_chat, :pu, :qwen) AS p6 \gset
SELECT forget_pending_replies() AS forgotten \gset
SELECT pg_temp.ok('the backend, starting, forgets every reply recorded as being written',
  :forgotten = 2 AND NOT EXISTS (SELECT 1 FROM pending_replies));
SELECT pg_temp.refused('  which cannot be finished after',
  format('SELECT finish_reply(pg_temp.t(%L), %s, %L, NULL, %L, NULL, NULL, NULL)', 'alex', :p5, 'x', 'complete'), 'no_such_reply');

-- Files ---------------------------------------------------------------------

SELECT add_file(pg_temp.t('alex'), 'image', 'images/beach.png', ' beach.png ', 1234, 'image/png') AS beach \gset
SELECT pg_temp.ok('a person records a file in their folder',
  (SELECT kind = 'image' AND path = 'images/beach.png' AND name = 'beach.png' AND size = 1234
          AND mime_type = 'image/png' AND messages = 0
   FROM files(pg_temp.t('alex')) WHERE file_id = :beach));
SELECT pg_temp.refused('a path that climbs out of the folder',
  $$SELECT add_file(pg_temp.t('alex'), 'image', '../x.png', 'x.png', 1, 'image/png')$$, 'path_invalid');
SELECT pg_temp.refused('a path that climbs out partway',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/../../x.png', 'x.png', 1, 'image/png')$$, 'path_invalid');
SELECT pg_temp.refused('an absolute path',
  $$SELECT add_file(pg_temp.t('alex'), 'image', '/etc/passwd', 'x', 1, 'text/plain')$$, 'path_invalid');
SELECT pg_temp.refused('a path with an empty part',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images//x.png', 'x.png', 1, 'image/png')$$, 'path_invalid');
SELECT pg_temp.refused('a path with a "." part',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/./x.png', 'x.png', 1, 'image/png')$$, 'path_invalid');
SELECT pg_temp.refused('a path with a space',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/x y.png', 'x.png', 1, 'image/png')$$, 'path_invalid');
SELECT pg_temp.refused('a path already recorded',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/beach.png', 'b.png', 1, 'image/png')$$, 'path_taken');
SELECT add_file(pg_temp.t('sam'), 'image', 'images/beach.png', 'beach.png', 10, 'image/png') AS sams_beach \gset
SELECT pg_temp.ok('another person may use the same path in their own folder', :sams_beach IS NOT NULL);
SELECT pg_temp.refused('a kind of file that does not exist',
  $$SELECT add_file(pg_temp.t('alex'), 'video', 'v/x.mp4', 'x.mp4', 1, 'video/mp4')$$, 'kind_invalid');
SELECT pg_temp.refused('a type in uppercase',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/y.png', 'y.png', 1, 'Image/PNG')$$, 'mime_type_invalid');
SELECT pg_temp.refused('a negative size',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/y.png', 'y.png', -1, 'image/png')$$, 'size_invalid');
SELECT pg_temp.refused('an empty name',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/y.png', '  ', 1, 'image/png')$$, 'name_invalid');
SELECT pg_temp.refused('no name',
  $$SELECT add_file(pg_temp.t('alex'), 'image', 'images/y.png', NULL, 1, 'image/png')$$, 'name_invalid');

SELECT add_file(pg_temp.t('alex'), 'image', 'images/map.jpg', 'map.jpg', 99, 'image/jpeg') AS map \gset
SELECT add_user_message(pg_temp.t('alex'), :trip, :imported, 'Look at these', ARRAY[:map, :beach]) AS u3 \gset
SELECT pg_temp.ok('a person attaches their files to a message, in the order given',
  (SELECT files -> 0 ->> 'name' = 'map.jpg' AND files -> 1 ->> 'name' = 'beach.png'
   FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :u3));
SELECT pg_temp.ok('  and the list of files counts the messages each is attached to',
  (SELECT messages FROM files(pg_temp.t('alex')) WHERE file_id = :beach) = 1);
SELECT add_user_message(pg_temp.t('alex'), :trip, :imported, NULL, ARRAY[:map]) AS u3b \gset
SELECT pg_temp.ok('a message may have a file and no text',
  (SELECT content = '' AND jsonb_array_length(files) = 1 FROM messages(pg_temp.t('alex'), :trip) WHERE message_id = :u3b));
SELECT pg_temp.refused('attaching someone else''s file',
  format('SELECT add_user_message(pg_temp.t(%L), %s, %s, %L, ARRAY[%s]::bigint[])', 'alex', :trip, :imported, 'x', :sams_beach), 'no_such_file');
SELECT pg_temp.refused('attaching the same file twice',
  format('SELECT add_user_message(pg_temp.t(%L), %s, %s, %L, ARRAY[%s, %s]::bigint[])', 'alex', :trip, :imported, 'x', :map, :map), 'files_invalid');
SELECT pg_temp.ok('the backend reads a file by the account''s id and its path',
  (SELECT account_id = :'alex_id' AND path = 'images/beach.png' AND mime_type = 'image/png'
   FROM file_access(pg_temp.t('alex'), :beach)));
SELECT pg_temp.refused('another person cannot read a file',
  format('SELECT file_access(pg_temp.t(%L), %s)', 'sam', :beach), 'no_such_file');
SELECT pg_temp.refused('  or delete it',
  format('SELECT delete_file(pg_temp.t(%L), %s)', 'sam', :beach), 'no_such_file');
SELECT pg_temp.ok('deleting a file gives back its path, for the backend to delete it from disk',
  delete_file(pg_temp.t('alex'), :beach) = 'images/beach.png');
SELECT pg_temp.ok('  and detaches it from its messages, which stay',
  EXISTS (SELECT 1 FROM messages WHERE message_id = :u3)
  AND (SELECT array_agg(file_id) FROM message_files WHERE message_id = :u3) = ARRAY[:map]::bigint[]);

-- A connection removed ---------------------------------------------------------

SELECT set_conversation_model(pg_temp.t('alex'), :untitled, :llama);
SELECT delete_connection(pg_temp.t('alex'), :box);
SELECT pg_temp.ok('removing a connection leaves its replies, with their model''s and connection''s names',
  (SELECT model_id IS NULL AND model_name = 'llama3' AND connection_name = 'box' FROM messages WHERE message_id = :r2b));
SELECT pg_temp.ok('  and a conversation that used one of its models has none',
  (SELECT model_id IS NULL FROM conversation(pg_temp.t('alex'), :untitled)));
SELECT set_conversation_model(pg_temp.t('alex'), :untitled, :qwen);
SELECT pg_temp.ok('  until the person picks another',
  (SELECT model_name FROM conversation(pg_temp.t('alex'), :untitled)) = 'qwen3-4b');
SELECT pg_temp.refused('switching to a model the last check did not find',
  format('SELECT set_conversation_model(pg_temp.t(%L), %s, %s)', 'alex', :untitled, :gone), 'model_unavailable');

-- Export and import ------------------------------------------------------------

-- An export of a conversation, as the backend sends it back in, each image a
-- file of its own under imported/ in the account's folder, of one byte.
CREATE FUNCTION pg_temp.rehomed(p_conversation jsonb) RETURNS jsonb
LANGUAGE sql AS $$
  SELECT jsonb_set(p_conversation, '{messages}', coalesce((
    SELECT jsonb_agg(jsonb_set(m, '{images}', coalesce((
             SELECT jsonb_agg(i || jsonb_build_object('path', format('imported/%s/%s/%s', k, n, i->>'path'), 'size', 1)
                              ORDER BY n)
             FROM jsonb_array_elements(m->'images') WITH ORDINALITY AS x(i, n)), '[]')) ORDER BY k)
    FROM jsonb_array_elements(p_conversation->'messages') WITH ORDINALITY AS y(m, k)), '[]'))
$$;

SELECT add_file(pg_temp.t('alex'), 'image', 'images/sea.png', 'sea.png', 5, 'image/png') AS sea \gset
SELECT add_user_message(pg_temp.t('alex'), :trip, :imported, 'Two pictures', ARRAY[:sea, :map]) AS u4 \gset
SELECT choose_version(pg_temp.t('alex'), :r2);
SELECT conversation AS trip_export FROM export_conversations(pg_temp.t('alex'), ARRAY[:trip]) \gset
SELECT pg_temp.ok('an export holds a conversation''s every version, in the order they were added',
  (SELECT array_agg((e->>'id')::bigint) FROM jsonb_array_elements((:'trip_export'::jsonb)->'messages') e)
  = (SELECT array_agg(message_id ORDER BY message_id) FROM messages WHERE conversation_id = :trip));
SELECT pg_temp.ok('  with its title',
  (:'trip_export'::jsonb)->>'title' = (SELECT title FROM conversations WHERE conversation_id = :trip));
SELECT pg_temp.ok('  its model by name and connection',
  (:'trip_export'::jsonb)->'model' = '{"name": "qwen3-4b", "connection": "pi"}'::jsonb);
SELECT pg_temp.ok('  and its leaf',
  ((:'trip_export'::jsonb)->>'leaf')::bigint = (SELECT leaf_id FROM conversations WHERE conversation_id = :trip));
SELECT pg_temp.ok('  each message with its parent, names, state and error',
  (SELECT (m->>'parent')::bigint = :u2b AND m->>'state' = 'failed' AND m->>'error' = 'unreachable'
          AND m->>'model' = 'qwen3-4b' AND m->>'connection' = 'pi'
   FROM jsonb_array_elements((:'trip_export'::jsonb)->'messages') m WHERE (m->>'id')::bigint = :failed));
SELECT pg_temp.ok('  and its images in order, by path, name and type',
  (SELECT m->'images' = '[{"path": "images/sea.png", "name": "sea.png", "mime_type": "image/png"},
                          {"path": "images/map.jpg", "name": "map.jpg", "mime_type": "image/jpeg"}]'::jsonb
   FROM jsonb_array_elements((:'trip_export'::jsonb)->'messages') m WHERE (m->>'id')::bigint = :u4));
SELECT pg_temp.ok('everything exported is every conversation of one''s own',
  (SELECT count(*) FROM export_conversations(pg_temp.t('alex'), NULL))
  = (SELECT count(*) FROM conversations WHERE account_id = :'alex_id'));
SELECT pg_temp.refused('another person''s conversation is not exported',
  format('SELECT export_conversations(pg_temp.t(%L), ARRAY[%s]::bigint[])', 'sam', :trip), 'no_such_conversation');
SELECT pg_temp.ok('one reply is exported with the message it answers, which has no parent there',
  (SELECT array_agg(array[(m->>'id')::bigint, (m->>'parent')::bigint]) = ARRAY[[:u2, NULL], [:r2, :u2]]::bigint[][]
          AND (e->>'leaf')::bigint = :r2
   FROM (SELECT export_message(pg_temp.t('alex'), :r2) AS e) x, jsonb_array_elements(e->'messages') m
   GROUP BY e));
SELECT pg_temp.ok('  and a person''s message alone',
  (SELECT jsonb_array_length(export_message(pg_temp.t('alex'), :u2)->'messages')) = 1);
SELECT pg_temp.refused('  but not another person''s',
  format('SELECT export_message(pg_temp.t(%L), %s)', 'sam', :r2), 'no_such_message');

SELECT create_conversation(pg_temp.t('alex'), 'Long', :qwen) AS long \gset
SELECT add_user_message(pg_temp.t('alex'), :long, NULL, 'q1', NULL) AS q1 \gset
SELECT add_reply(pg_temp.t('alex'), :long, :q1, :qwen, NULL, 'a1', NULL, 'complete', NULL, 1, 1) AS a1 \gset
SELECT add_user_message(pg_temp.t('alex'), :long, :a1, 'q2', NULL) AS q2 \gset
SELECT add_reply(pg_temp.t('alex'), :long, :q2, :qwen, NULL, 'a2', NULL, 'complete', NULL, 1, 1) AS a2 \gset
SELECT add_user_message(pg_temp.t('alex'), :long, :a2, 'q3', NULL) AS q3 \gset
SELECT add_reply(pg_temp.t('alex'), :long, :q3, :qwen, NULL, 'a3', NULL, 'complete', NULL, 1, 1) AS a3 \gset
SELECT export_messages(pg_temp.t('alex'), :long, ARRAY[:a3, :q1, :a1, :q3]::bigint[]) AS chosen \gset
SELECT pg_temp.ok('several messages are exported in order, each following the one chosen before it',
  (SELECT array_agg(array[(m->>'id')::bigint, (m->>'parent')::bigint])
   FROM jsonb_array_elements((:'chosen'::jsonb)->'messages') m)
    = ARRAY[[:q1, NULL], [:a1, :q1], [:q3, :a1], [:a3, :q3]]::bigint[][]
  AND ((:'chosen'::jsonb)->>'leaf')::bigint = :a3);
SELECT (import_conversations(pg_temp.t('alex'), jsonb_build_array(:'chosen'::jsonb)))[1] AS chosen_copy \gset
SELECT pg_temp.ok('  and come back in as one conversation',
  (SELECT array_agg(content ORDER BY message_id) FROM messages(pg_temp.t('alex'), :chosen_copy)) = ARRAY['q1', 'a1', 'q3', 'a3']);
SELECT pg_temp.refused('  but not replies without their questions',
  format('SELECT export_messages(pg_temp.t(%L), %s, ARRAY[%s, %s]::bigint[])', 'alex', :long, :a1, :a3), 'messages_invalid');
SELECT pg_temp.refused('  nor none',
  format('SELECT export_messages(pg_temp.t(%L), %s, ARRAY[]::bigint[])', 'alex', :long), 'messages_invalid');
SELECT pg_temp.refused('  nor one of another conversation',
  format('SELECT export_messages(pg_temp.t(%L), %s, ARRAY[%s, %s]::bigint[])', 'alex', :long, :q1, :r2), 'no_such_message');
SELECT pg_temp.refused('  nor another person''s',
  format('SELECT export_messages(pg_temp.t(%L), %s, ARRAY[%s]::bigint[])', 'sam', :long, :q1), 'no_such_conversation');
SELECT delete_conversation(pg_temp.t('alex'), :chosen_copy), delete_conversation(pg_temp.t('alex'), :long);

SELECT (import_conversations(pg_temp.t('alex'), jsonb_build_array(pg_temp.rehomed(:'trip_export'::jsonb))))[1] AS copy \gset
SELECT pg_temp.ok('an import gives back the conversation, its title, settings and times',
  (SELECT row(c.title, c.system_prompt, c.output_limit, c.created_at, c.updated_at)
          IS NOT DISTINCT FROM row(o.title, o.system_prompt, o.output_limit, o.created_at, o.updated_at)
   FROM conversations c, conversations o WHERE c.conversation_id = :copy AND o.conversation_id = :trip));
SELECT pg_temp.ok('  every message in its place, with its time, its names and no model',
  (SELECT array_agg(row(role, content, reasoning, model_name, connection_name, state, error, created_at)::text
                    ORDER BY message_id)
   FROM messages WHERE conversation_id = :copy)
  = (SELECT array_agg(row(role, content, reasoning, model_name, connection_name, state, error, created_at)::text
                      ORDER BY message_id)
     FROM messages WHERE conversation_id = :trip)
  AND NOT EXISTS (SELECT 1 FROM messages WHERE conversation_id = :copy AND model_id IS NOT NULL));
SELECT pg_temp.ok('  showing the same path, with the same versions',
  (SELECT array_agg(row(role, content, version, versions)::text ORDER BY n)
   FROM messages(pg_temp.t('alex'), :copy) WITH ORDINALITY AS r(message_id, parent_id, role, content, reasoning,
     model_id, model_name, connection_name, prompt_tokens, completion_tokens, state, error, created_at, version,
     versions, files, version_ids, n))
  = (SELECT array_agg(row(role, content, version, versions)::text ORDER BY n)
     FROM messages(pg_temp.t('alex'), :trip) WITH ORDINALITY AS r(message_id, parent_id, role, content, reasoning,
       model_id, model_name, connection_name, prompt_tokens, completion_tokens, state, error, created_at, version,
       versions, files, version_ids, n)));
SELECT pg_temp.ok('  the model one may use of that name and connection',
  (SELECT model_id FROM conversations WHERE conversation_id = :copy) = :qwen);
SELECT pg_temp.ok('  and its images as files of one''s own, in order',
  (SELECT array_agg(f.name ORDER BY mf.position) FILTER (WHERE f.path LIKE 'imported/%' AND f.account_id = :'alex_id')
   FROM messages m JOIN message_files mf ON mf.message_id = m.message_id JOIN files f ON f.file_id = mf.file_id
   WHERE m.conversation_id = :copy AND m.content = 'Two pictures')
  = ARRAY['sea.png', 'map.jpg']);

SELECT count(*) AS before_imports FROM conversations \gset
SELECT pg_temp.refused('an import that is not a list',
  $$SELECT import_conversations(pg_temp.t('alex'), '{}')$$, 'import_invalid');
SELECT pg_temp.refused('a message whose parent is not an earlier one',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "messages": [
      {"id": 1, "parent": 9, "role": "user", "content": "x", "created_at": "2026-01-01T00:00:00Z"}]}]')$$,
  'import_invalid');
SELECT pg_temp.refused('a message id given twice',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "messages": [
      {"id": 1, "role": "user", "content": "x", "created_at": "2026-01-01T00:00:00Z"},
      {"id": 1, "role": "user", "content": "y", "created_at": "2026-01-01T00:00:00Z"}]}]')$$, 'import_invalid');
SELECT pg_temp.refused('a leaf that is none of its messages',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "leaf": 2, "messages": [
      {"id": 1, "role": "user", "content": "x", "created_at": "2026-01-01T00:00:00Z"}]}]')$$, 'import_invalid');
SELECT pg_temp.refused('a time that is not one',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "not a time", "messages": []}]')$$,
  'import_invalid');
SELECT pg_temp.refused('a reply that opens the conversation',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "messages": [
      {"id": 1, "role": "assistant", "content": "x", "model": "m", "created_at": "2026-01-01T00:00:00Z"}]}]')$$,
  'parent_invalid');
SELECT pg_temp.refused('a failed reply without its error',
  $$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "messages": [
      {"id": 1, "role": "user", "content": "x", "created_at": "2026-01-01T00:00:00Z"},
      {"id": 2, "parent": 1, "role": "assistant", "model": "m", "state": "failed",
       "created_at": "2026-01-01T00:00:00Z"}]}]')$$, 'error_invalid');
SELECT pg_temp.refused('a title too long, after a conversation that would be imported',
  format($$SELECT import_conversations(pg_temp.t('alex'), '[{"created_at": "2026-01-01T00:00:00Z", "messages": []},
      {"title": "%s", "created_at": "2026-01-01T00:00:00Z", "messages": []}]')$$, repeat('x', 201)), 'title_invalid');
SELECT pg_temp.ok('  and none of a refused import''s conversations is added',
  (SELECT count(*) FROM conversations) = :before_imports);
SELECT (import_conversations(pg_temp.t('sam'), '[{"title": "Dated", "created_at": "2025-05-05T05:05:05Z",
  "messages": [{"id": 7, "role": "user", "content": "x", "created_at": "2025-05-05T05:05:06Z"}]}]'))[1] AS dated \gset
SELECT pg_temp.ok('an imported message keeps its time',
  (SELECT created_at FROM messages WHERE conversation_id = :dated) = '2025-05-05T05:05:06Z');
SELECT (import_conversations(pg_temp.t('sam'),
  '[{"title": "Empty", "created_at": "2025-05-05T05:05:05Z", "model": {"name": "qwen3-4b", "connection": "nowhere"}}]'))[1]
  AS empty \gset
SELECT pg_temp.ok('an import with no messages, no leaf and no model one may use is a conversation of its own, with its time',
  (SELECT title = 'Empty' AND leaf_id IS NULL AND model_id IS NULL AND created_at = '2025-05-05T05:05:05Z'
          AND updated_at = created_at AND account_id = :'sam_id'
   FROM conversations WHERE conversation_id = :empty));

-- Searching ------------------------------------------------------------------

SELECT create_conversation(pg_temp.t('alex'), 'Quokka facts', :qwen) AS s1 \gset
SELECT add_user_message(pg_temp.t('alex'), :s1, NULL, 'Where do zyzzyva weevils live?', NULL) AS s1u1 \gset
SELECT add_reply(pg_temp.t('alex'), :s1, :s1u1, :qwen, NULL, 'A ZYZZYVA lives 100% in palms_here', 'zyzzyva reasoning', 'complete', NULL, 1, 1) AS s1r1 \gset
SELECT add_user_message(pg_temp.t('alex'), :s1, NULL, 'Edited, without the word', NULL) AS s1u2 \gset
SELECT create_conversation(pg_temp.t('alex'), 'Zyzzyva and weevils', :qwen) AS s2 \gset
UPDATE conversations SET updated_at = now() - interval '1 day' WHERE conversation_id = :s2;
SELECT create_conversation(pg_temp.t('sam'), 'Zyzzyva too', NULL) AS s3 \gset
SELECT pg_temp.ok('a search finds messages in any version and titles, of one''s own conversations, the latest first',
  (SELECT array_agg(array[conversation_id, message_id, total]) FROM search_conversations(pg_temp.t('alex'), 'zyzzyva', 50))
    = ARRAY[[:s1, :s1r1, 2], [:s1, :s1u1, 2], [:s2, NULL, 0]]::bigint[][]);
SELECT pg_temp.ok('  saying which are not in the version shown',
  (SELECT bool_and(other) FROM search_conversations(pg_temp.t('alex'), 'zyzzyva', 50) WHERE message_id IS NOT NULL));
SELECT choose_version(pg_temp.t('alex'), :s1u1);
SELECT pg_temp.ok('  and which are, once chosen',
  (SELECT bool_and(NOT other) FROM search_conversations(pg_temp.t('alex'), 'zyzzyva', 50) WHERE message_id IS NOT NULL));
SELECT pg_temp.ok('  every word is needed, in any order and case, in the one text',
  (SELECT array_agg(coalesce(message_id, 0)) FROM search_conversations(pg_temp.t('alex'), '  WEEVILS   zyzzyva ', 50))
    = ARRAY[:s1u1, 0]::bigint[]);
SELECT pg_temp.ok('  a % and a _ are themselves',
  (SELECT count(*) FROM search_conversations(pg_temp.t('alex'), '100% palms_', 50)) = 1
  AND NOT EXISTS (SELECT 1 FROM search_conversations(pg_temp.t('alex'), 'zyz%va', 50)));
SELECT pg_temp.ok('  a model''s reasoning is not searched, and no words find nothing',
  NOT EXISTS (SELECT 1 FROM search_conversations(pg_temp.t('alex'), 'zyzzyva reasoning', 50))
  AND NOT EXISTS (SELECT 1 FROM search_conversations(pg_temp.t('alex'), '  ', 50)));
SELECT pg_temp.ok('  and no more conversations come back than asked for',
  (SELECT count(DISTINCT conversation_id) FROM search_conversations(pg_temp.t('alex'), 'zyzzyva', 1)) = 1);
SELECT pg_temp.ok('  nor more than three messages of one, those shown first, with the number found',
  (SELECT count(*) = 3 AND min(total) = 5 AND bool_and(NOT other) FROM (
     SELECT add_user_message(pg_temp.t('alex'), :s1, :s1r1, 'zyzzyva again', NULL) AS u) a,
     LATERAL (SELECT add_reply(pg_temp.t('alex'), :s1, a.u, :qwen, NULL, 'zyzzyva reply', NULL, 'complete', NULL, 1, 1) AS r) b,
     LATERAL (SELECT add_user_message(pg_temp.t('alex'), :s1, b.r, 'zyzzyva last', NULL) AS l) d,
     LATERAL (SELECT * FROM search_conversations(pg_temp.t('alex'), 'zyzzyva', 50) WHERE d.l > 0 AND message_id IS NOT NULL) e));
SELECT delete_conversation(pg_temp.t('alex'), :s1), delete_conversation(pg_temp.t('alex'), :s2),
  delete_conversation(pg_temp.t('sam'), :s3);

-- Deleting -------------------------------------------------------------------

SELECT add_file(pg_temp.t('alex'), 'image', 'images/only.png', 'only.png', 5, 'image/png') AS only_here \gset
SELECT add_file(pg_temp.t('alex'), 'image', 'images/earlier.png', 'earlier.png', 6, 'image/png') AS earlier \gset
SELECT add_file(pg_temp.t('alex'), 'image', 'images/shared.png', 'shared.png', 7, 'image/png') AS shared \gset
SELECT add_file(pg_temp.t('alex'), 'image', 'images/unused.png', 'unused.png', 8, 'image/png') AS unused \gset
SELECT create_conversation(pg_temp.t('alex'), 'With files', NULL) AS filed \gset
SELECT create_conversation(pg_temp.t('alex'), 'Another', NULL) AS another \gset
SELECT add_user_message(pg_temp.t('alex'), :filed, NULL, 'first', ARRAY[:earlier, :shared]::bigint[]);
SELECT add_user_message(pg_temp.t('alex'), :filed, NULL, 'edited', ARRAY[:only_here, :shared]::bigint[]);
SELECT add_user_message(pg_temp.t('alex'), :another, NULL, 'again', ARRAY[:shared]::bigint[]);
SELECT pg_temp.ok('a conversation''s files are those in any version of its messages and in no other conversation',
  (SELECT array_agg(file_id) FROM conversation_files(pg_temp.t('alex'), :filed)) = ARRAY[:only_here, :earlier]::bigint[]);
SELECT pg_temp.ok('  and there are none where every file is used elsewhere too',
  NOT EXISTS (SELECT 1 FROM conversation_files(pg_temp.t('alex'), :another)));
SELECT pg_temp.refused('  which another person cannot see',
  format('SELECT conversation_files(pg_temp.t(%L), %s)', 'sam', :filed), 'no_such_conversation');
SELECT pg_temp.refused('  or delete',
  format('SELECT delete_conversation_and_files(pg_temp.t(%L), %s)', 'sam', :filed), 'no_such_conversation');
SELECT pg_temp.ok('deleting a conversation with its files gives back their paths',
  (SELECT array_agg(p ORDER BY p) FROM delete_conversation_and_files(pg_temp.t('alex'), :filed) p)
    = ARRAY['images/earlier.png', 'images/only.png']);
SELECT pg_temp.ok('  and deletes it and their records, and keeps the file used elsewhere and the one used nowhere',
  NOT EXISTS (SELECT 1 FROM conversations WHERE conversation_id = :filed)
  AND (SELECT array_agg(file_id ORDER BY file_id) FROM files
       WHERE file_id IN (:only_here, :earlier, :shared, :unused)) = ARRAY[:shared, :unused]::bigint[]
  AND EXISTS (SELECT 1 FROM message_files WHERE file_id = :shared));
SELECT delete_conversation(pg_temp.t('alex'), :trip);
SELECT pg_temp.ok('deleting a conversation deletes every version of its messages',
  NOT EXISTS (SELECT 1 FROM conversations WHERE conversation_id = :trip)
  AND NOT EXISTS (SELECT 1 FROM messages WHERE conversation_id = :trip));
SELECT pg_temp.ok('  and keeps the files that were attached',
  EXISTS (SELECT 1 FROM files WHERE file_id = :map));
SELECT create_conversation(pg_temp.t('sam'), 'Hello', NULL) AS sams_chat \gset
SELECT add_user_message(pg_temp.t('sam'), :sams_chat, NULL, 'hello', ARRAY[:sams_beach]::bigint[]);
SELECT admin_delete_account(pg_temp.t('alex'), :'sam_id');
SELECT pg_temp.ok('deleting an account deletes its conversations, their messages, and its files',
  NOT EXISTS (SELECT 1 FROM conversations WHERE account_id = :'sam_id')
  AND NOT EXISTS (SELECT 1 FROM messages WHERE conversation_id = :sams_chat)
  AND NOT EXISTS (SELECT 1 FROM files WHERE account_id = :'sam_id'));

ROLLBACK;
