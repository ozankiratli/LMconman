-- Tests of connections and models, as the owner role, in one transaction that
-- is rolled back. Expects a freshly built and seeded schema with self sign-up
-- open. Keys are made-up bytes; nothing is sent to a server.

BEGIN;
\ir helpers.sql

SELECT sign_up_password('alex', NULL, 'salt-alex', pg_temp.pw('alex'), pg_temp.t('alex'), '1 hour', '1 day');
SELECT sign_up_password('sam', NULL, 'salt-sam', pg_temp.pw('sam'), pg_temp.t('sam'), '1 hour', '1 day');

-- Adding a connection ----------------------------------------------------------

SELECT pg_temp.refused('a member cannot add a connection',
  $$SELECT admin_create_connection(pg_temp.t('sam'), 'pi', 'http://pi.example.lan:8080/v1', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'not_admin');
SELECT admin_create_connection(pg_temp.t('alex'), '  pi  ', 'http://pi.example.lan:8080/v1', NULL, '\x6b6579'::bytea, pg_temp.fp('\x6b6579'::bytea), 60, 300) AS pi \gset
SELECT pg_temp.ok('the admin adds a connection, its name trimmed',
  (SELECT name FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi) = 'pi');
SELECT pg_temp.ok('  with a key, which the listing shows only as present',
  (SELECT has_key FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.ok('  not yet checked',
  (SELECT checked_at IS NULL AND models_found = 0 FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.refused('a name already taken',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'pi', 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'name_taken');
SELECT pg_temp.refused('an empty name',
  $$SELECT admin_create_connection(pg_temp.t('alex'), '  ', 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'name_invalid');
SELECT pg_temp.refused('no name',
  $$SELECT admin_create_connection(pg_temp.t('alex'), NULL, 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'name_invalid');
SELECT pg_temp.refused('a base URL that is not http or https',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'ftp://box.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'base_url_invalid');
SELECT pg_temp.refused('a base URL with a space',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'base_url_invalid');
SELECT pg_temp.refused('no base URL',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', NULL, NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'base_url_invalid');
SELECT pg_temp.refused('a protocol LMconman does not speak',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box.example.lan', 'vllm', NULL, pg_temp.fp(NULL), 60, 300)$$, 'protocol_invalid');
SELECT pg_temp.refused('an empty key',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box.example.lan', NULL, '\x'::bytea, pg_temp.fp('\x'::bytea), 60, 300)$$, 'api_key_invalid');
SELECT pg_temp.ok('  with its two timeouts, in seconds',
  (SELECT connect_timeout = 60 AND answer_timeout = 300 FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.refused('a timeout of 0 seconds',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box.example.lan', NULL, NULL, pg_temp.fp(NULL), 0, 300)$$, 'connect_timeout_invalid');
SELECT pg_temp.refused('no timeout for an answer',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'http://box.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, NULL)$$, 'answer_timeout_invalid');
SELECT pg_temp.refused('a member is not confirmed as the admin',
  $$SELECT admin_confirm(pg_temp.t('sam'))$$, 'not_admin');
SELECT pg_temp.passes('the admin is confirmed', $$SELECT admin_confirm(pg_temp.t('alex'))$$);
SELECT pg_temp.ok('the members have no models before a check',
  NOT EXISTS (SELECT 1 FROM models(pg_temp.t('sam'))));

-- Checking it ----------------------------------------------------------------------

SELECT pg_temp.refused('a member cannot record a check',
  format($$SELECT record_check(pg_temp.t('sam'), %s, 'openai', NULL, '[]')$$, :pi), 'not_admin');
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL,
  '[{"name": "qwen3-4b", "chat": true, "images": false, "context": 4096},
    {"name": "whisper", "chat": false, "speech": true}]');
SELECT pg_temp.ok('a check records the protocol detected and that it succeeded',
  (SELECT detected_protocol = 'openai' AND check_error IS NULL AND checked_at = now()
   FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.ok('  and the models found',
  (SELECT models_found FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi) = 2);
SELECT pg_temp.ok('a member sees the models, with their connection',
  (SELECT array_agg(name || '@' || connection_name ORDER BY name) FROM models(pg_temp.t('sam')))
  = ARRAY['qwen3-4b@pi', 'whisper@pi']);
SELECT pg_temp.ok('  and what each can do, as reported',
  (SELECT chat AND NOT images AND speech IS NULL AND context = 4096
   FROM models(pg_temp.t('sam')) WHERE name = 'qwen3-4b'));
SELECT pg_temp.ok('  NULL where nothing was reported',
  (SELECT images IS NULL AND context IS NULL FROM models(pg_temp.t('sam')) WHERE name = 'whisper'));
SELECT model_id AS qwen FROM models(pg_temp.t('sam')) WHERE name = 'qwen3-4b' \gset
SELECT model_id AS whisper FROM models(pg_temp.t('sam')) WHERE name = 'whisper' \gset

-- The admin's values ------------------------------------------------------------------

SELECT pg_temp.refused('a member cannot set what a model can do',
  format('SELECT set_model(pg_temp.t(%L), %s, NULL, NULL, NULL, 8192)', 'sam', :qwen), 'not_admin');
SELECT set_model(pg_temp.t('alex'), :qwen, NULL, true, NULL, 8192);
SELECT pg_temp.ok('a value the admin sets wins over the reported one',
  (SELECT images AND context = 8192 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen));
SELECT pg_temp.ok('  and the admin sees both',
  (SELECT reported_context = 4096 AND set_context = 8192 AND NOT reported_images AND set_images
   FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT pg_temp.refused('a context window of 0',
  format('SELECT set_model(pg_temp.t(%L), %s, NULL, NULL, NULL, 0)', 'alex', :qwen), 'context_invalid');
SELECT pg_temp.refused('a model that does not exist',
  $$SELECT set_model(pg_temp.t('alex'), -1, NULL, NULL, NULL, NULL)$$, 'no_such_model');
SELECT set_model(pg_temp.t('alex'), :whisper, NULL, NULL, NULL, 448);

-- Checking again ----------------------------------------------------------------------

SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL,
  '[{"name": "qwen3-4b", "chat": true, "images": false, "context": 32768}]');
SELECT pg_temp.ok('a model the next check does not find disappears for members',
  (SELECT array_agg(name) FROM models(pg_temp.t('sam'))) = ARRAY['qwen3-4b']);
SELECT pg_temp.ok('  and is kept for the admin, marked not found',
  (SELECT NOT present FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :whisper));
SELECT pg_temp.ok('the newly reported value is kept, and the admin''s still wins',
  (SELECT reported_context = 32768 FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen)
  AND (SELECT context = 8192 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen));
SELECT pg_temp.refused('a model not found cannot be used',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'sam', :whisper), 'model_unavailable');
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL,
  '[{"name": "qwen3-4b", "chat": true, "context": 32768, "counts": true}, {"name": "whisper", "speech": true}]');
SELECT pg_temp.ok('a model found again comes back with the same id and the admin''s values',
  (SELECT context = 448 FROM models(pg_temp.t('sam')) WHERE model_id = :whisper));
SELECT pg_temp.ok('a value a check does not report keeps the one reported before',
  (SELECT reported_images IS FALSE FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen)
  AND (SELECT reported_chat IS FALSE FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :whisper));
SELECT pg_temp.ok('whether a model''s server counts tokens is recorded, false where not reported',
  (SELECT counts_tokens FROM model_access(pg_temp.t('sam'), :qwen))
  AND NOT (SELECT counts_tokens FROM model_access(pg_temp.t('sam'), :whisper)));

SELECT record_check(pg_temp.t('alex'), :pi, NULL, 'unreachable', NULL);
SELECT pg_temp.ok('a failed check records its error',
  (SELECT check_error = 'unreachable' FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.ok('  and leaves the models and the protocol detected as they were',
  (SELECT detected_protocol = 'openai' AND models_found = 2
   FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.ok('  and whether a model''s server counts tokens',
  (SELECT counts_tokens FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.refused('an empty error',
  format($$SELECT record_check(pg_temp.t('alex'), %s, NULL, '', NULL)$$, :pi), 'check_error_invalid');

SELECT pg_temp.refused('a check whose models are not a list',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '{"name": "m"}')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a check with no models given',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, NULL)$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a model with no name',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"chat": true}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a model with an empty name',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": ""}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('the same model twice',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": "m"}, {"name": "m"}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a capability that is not true or false',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": "m", "chat": "maybe"}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('counting tokens that is not true or false',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": "m", "counts": "maybe"}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a context window that is not a whole number',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": "m", "context": 40.5}]')$$, :pi), 'models_invalid');
SELECT pg_temp.refused('a reported context window below 1',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'openai', NULL, '[{"name": "m", "context": -1}]')$$, :pi), 'context_invalid');
SELECT pg_temp.refused('a protocol detected that LMconman does not speak',
  format($$SELECT record_check(pg_temp.t('alex'), %s, 'vllm', NULL, '[]')$$, :pi), 'detected_protocol_invalid');
SELECT pg_temp.ok('  and a refused check changes nothing',
  (SELECT models_found = 2 AND check_error = 'unreachable' FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));

-- Using a model -------------------------------------------------------------------------

SELECT pg_temp.ok('a member gets what the backend needs to use a model',
  (SELECT model_name = 'qwen3-4b' AND context = 8192 AND base_url = 'http://pi.example.lan:8080/v1'
          AND protocol = 'openai' AND api_key = '\x6b6579'::bytea
   FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.ok('  and whether it reads images: the admin''s value over the reported one, NULL when unknown',
  (SELECT images FROM model_access(pg_temp.t('sam'), :qwen))
  AND (SELECT images IS NULL FROM model_access(pg_temp.t('sam'), :whisper)));
SELECT pg_temp.ok('  and whether it transcribes speech, NULL when unknown',
  (SELECT speech FROM model_access(pg_temp.t('sam'), :whisper))
  AND (SELECT speech IS NULL FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.ok('a connection made without requests at a time takes as many as come',
  (SELECT requests_at_a_time IS NULL FROM model_access(pg_temp.t('sam'), :qwen))
  AND (SELECT requests_at_a_time IS NULL FROM managed_connection(pg_temp.t('alex'), :pi)));
SELECT update_connection(pg_temp.t('alex'), :pi, 'pi', 'http://pi.example.lan:8080/v1', 'ollama', 60, 300, NULL);
SELECT pg_temp.ok('a protocol the admin chose wins over the one detected',
  (SELECT protocol FROM model_access(pg_temp.t('sam'), :qwen)) = 'ollama');
SELECT update_connection(pg_temp.t('alex'), :pi, 'pi', 'http://pi.example.lan:8080/v1', 'ollama', 120, 900, 1);
SELECT pg_temp.ok('the admin changes the timeouts, and the backend gets them to use a model',
  (SELECT connect_timeout = 120 AND answer_timeout = 900 FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.ok('  to check the connection',
  (SELECT connect_timeout = 120 AND answer_timeout = 900 FROM connection_access(pg_temp.t('alex'), :pi)));
SELECT pg_temp.ok('  and to refresh it',
  (SELECT connect_timeout = 120 AND answer_timeout = 900 FROM refresh_targets() WHERE connection_id = :pi));
SELECT pg_temp.ok('the admin sets requests at a time, and the backend gets them with the connection''s id to use a model',
  (SELECT requests_at_a_time = 1 AND connection_id = :pi FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.ok('  to test its models',
  (SELECT requests_at_a_time = 1 FROM connection_access(pg_temp.t('alex'), :pi)));
SELECT pg_temp.ok('  and the admin sees them',
  (SELECT requests_at_a_time = 1 FROM managed_connection(pg_temp.t('alex'), :pi))
  AND (SELECT requests_at_a_time = 1 FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :pi));
SELECT pg_temp.refused('requests at a time of 0',
  format($$SELECT update_connection(pg_temp.t('alex'), %s, 'pi', 'http://pi.example.lan:8080/v1', NULL, 60, 300, 0)$$, :pi), 'requests_at_a_time_invalid');
SELECT pg_temp.refused('a negative timeout',
  format($$SELECT update_connection(pg_temp.t('alex'), %s, 'pi', 'http://pi.example.lan:8080/v1', NULL, 60, -1, NULL)$$, :pi), 'answer_timeout_invalid');
SELECT pg_temp.refused('a model id that does not exist',
  $$SELECT model_access(pg_temp.t('sam'), -1)$$, 'no_such_model');
SELECT pg_temp.refused('no session',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'nobody', :qwen), 'session_invalid');

SELECT admin_create_connection(pg_temp.t('alex'), 'box', 'https://box.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300) AS box \gset
SELECT record_check(pg_temp.t('alex'), :box, NULL, NULL, '[{"name": "m", "counts": true}]');
SELECT model_id AS box_model FROM models(pg_temp.t('sam')) WHERE connection_name = 'box' \gset
SELECT pg_temp.ok('a new model whose server counts tokens is recorded so',
  (SELECT counts_tokens FROM models WHERE model_id = :box_model));
SELECT pg_temp.refused('a model whose protocol is neither chosen nor detected',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'sam', :box_model), 'protocol_unknown');
SELECT pg_temp.ok('a connection without a key gives none',
  (SELECT has_key FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :box) = false);

-- The scheduled refresh, with no session ------------------------------------------------

SELECT pg_temp.ok('the scheduled refresh lists every connection, with its key still encrypted',
  (SELECT array_agg(connection_id ORDER BY connection_id) FROM refresh_targets()) = ARRAY[:pi, :box]::bigint[]
  AND (SELECT api_key FROM refresh_targets() WHERE connection_id = :pi) = '\x6b6579'::bytea);
SELECT refresh_record_check(:box, 'ollama', NULL, '[{"name": "m"}, {"name": "n", "chat": true}]');
SELECT pg_temp.ok('  and records a check as the admin''s check does',
  (SELECT detected_protocol = 'ollama' AND models_found = 2 AND check_error IS NULL
   FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :box));
SELECT pg_temp.ok('  a model whose server no longer counts tokens among it',
  NOT (SELECT counts_tokens FROM model_access(pg_temp.t('sam'), :box_model)));
SELECT pg_temp.refused('  refusing what the admin''s check refuses',
  format($$SELECT refresh_record_check(%s, 'openai', NULL, '[{"name": ""}]')$$, :box), 'models_invalid');
SELECT pg_temp.refused('  and a connection that does not exist',
  $$SELECT refresh_record_check(-1, NULL, 'unreachable', NULL)$$, 'no_such_connection');
SELECT refresh_record_check(:box, NULL, 'timed out', NULL);
SELECT pg_temp.ok('  and a failed check',
  (SELECT check_error = 'timed out' AND models_found = 2
   FROM admin_connections(pg_temp.t('alex')) WHERE connection_id = :box));

-- What testing found ------------------------------------------------------------------

SELECT pg_temp.refused('a member cannot record tests',
  format('SELECT record_tests(pg_temp.t(%L), %s, true, NULL, NULL, NULL)', 'sam', :qwen), 'not_admin');
SELECT pg_temp.refused('tests of a model that does not exist',
  $$SELECT record_tests(pg_temp.t('alex'), -1, true, NULL, NULL, NULL)$$, 'no_such_model');
SELECT pg_temp.refused('a window found by testing that is not a positive number of tokens',
  format('SELECT record_tests(pg_temp.t(%L), %s, NULL, NULL, NULL, 0)', 'alex', :box_model), 'context_invalid');
SELECT pg_temp.ok('before any test, what neither the admin nor the server says is NULL',
  (SELECT speech IS NULL FROM models(pg_temp.t('sam')) WHERE model_id = :qwen)
  AND (SELECT chat IS NULL AND images IS NULL AND context IS NULL
       FROM models(pg_temp.t('sam')) WHERE model_id = :box_model));
SELECT record_tests(pg_temp.t('alex'), :qwen, NULL, true, true, 1000);
SELECT record_tests(pg_temp.t('alex'), :box_model, true, NULL, true, 2026);
SELECT record_tests(pg_temp.t('alex'), :whisper, true, NULL, NULL, NULL);
SELECT pg_temp.ok('what a test found counts where neither the admin nor the server says',
  (SELECT speech FROM models(pg_temp.t('sam')) WHERE model_id = :qwen)
  AND (SELECT speech FROM model_access(pg_temp.t('sam'), :qwen))
  AND (SELECT chat AND images AND context = 2026 FROM models(pg_temp.t('sam')) WHERE model_id = :box_model)
  AND (SELECT images AND context = 2026 FROM model_access(pg_temp.t('sam'), :box_model)));
SELECT set_model(pg_temp.t('alex'), :qwen, NULL, NULL, NULL, NULL);
SELECT pg_temp.ok('  and the server''s report wins over it',
  (SELECT NOT chat FROM models(pg_temp.t('sam')) WHERE model_id = :whisper)
  AND (SELECT NOT images AND context = 32768 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen)
  AND (SELECT context = 32768 FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.ok('  and the admin sees it, with when',
  (SELECT tested_speech AND tested_images AND tested_chat IS NULL AND tested_context = 1000 AND tested_at = now()
   FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT set_model(pg_temp.t('alex'), :qwen, NULL, true, false, 8192);
SELECT pg_temp.ok('the admin''s value wins over what a test found',
  (SELECT NOT speech AND context = 8192 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen));
SELECT set_model(pg_temp.t('alex'), :qwen, NULL, true, NULL, 8192);
SELECT record_tests(pg_temp.t('alex'), :qwen, NULL, NULL, NULL, NULL);
SELECT pg_temp.ok('a test not run leaves what was found before',
  (SELECT tested_speech AND tested_images AND tested_context = 1000
   FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT record_tests(pg_temp.t('alex'), :box_model, NULL, NULL, false, NULL);
SELECT pg_temp.ok('a test that finds a model does not do it records no, in place of a yes found before',
  (SELECT NOT images FROM models(pg_temp.t('sam')) WHERE model_id = :box_model));

-- Enabling and removing models -----------------------------------------------------------

SELECT pg_temp.refused('a member cannot disable a model',
  format('SELECT set_model_enabled(pg_temp.t(%L), %s, false)', 'sam', :qwen), 'not_admin');
SELECT pg_temp.refused('disabling a model that does not exist',
  $$SELECT set_model_enabled(pg_temp.t('alex'), -1, false)$$, 'no_such_model');
SELECT pg_temp.ok('a model is enabled when first found',
  (SELECT enabled FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT set_model_enabled(pg_temp.t('alex'), :qwen, false);
SELECT pg_temp.ok('a disabled model leaves the members'' list',
  NOT EXISTS (SELECT 1 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen));
SELECT pg_temp.ok('  and stays in the admin''s, disabled',
  (SELECT NOT enabled FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT pg_temp.refused('  and nothing is sent to it',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'sam', :qwen), 'model_unavailable');
SELECT pg_temp.refused('  nor is it chosen for a conversation',
  format('SELECT create_conversation(pg_temp.t(%L), %L, %s)', 'sam', 'x', :qwen), 'model_unavailable');
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL,
  '[{"name": "qwen3-4b", "chat": true, "context": 32768, "counts": true}, {"name": "whisper", "speech": true}]');
SELECT pg_temp.ok('  and a check that finds it keeps it disabled',
  (SELECT NOT enabled FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :qwen));
SELECT set_model_enabled(pg_temp.t('alex'), :qwen, true);
SELECT pg_temp.ok('enabled again, it is in the members'' list',
  EXISTS (SELECT 1 FROM models(pg_temp.t('sam')) WHERE model_id = :qwen));

SELECT pg_temp.refused('a member cannot remove a model',
  format('SELECT delete_model(pg_temp.t(%L), %s)', 'sam', :whisper), 'not_admin');
SELECT pg_temp.refused('removing a model that does not exist',
  $$SELECT delete_model(pg_temp.t('alex'), -1)$$, 'no_such_model');
SELECT create_conversation(pg_temp.t('sam'), 'notes', :whisper) AS notes \gset
SELECT delete_model(pg_temp.t('alex'), :whisper);
SELECT pg_temp.ok('the admin removes a model, and it leaves both lists',
  NOT EXISTS (SELECT 1 FROM connection_models(pg_temp.t('alex'), :pi) WHERE model_id = :whisper)
  AND NOT EXISTS (SELECT 1 FROM models(pg_temp.t('sam')) WHERE model_id = :whisper));
SELECT pg_temp.ok('  and a conversation that used it is kept, with no model',
  (SELECT model_id IS NULL FROM conversation(pg_temp.t('sam'), :notes)));
SELECT record_check(pg_temp.t('alex'), :pi, 'openai', NULL,
  '[{"name": "qwen3-4b", "chat": true, "context": 32768, "counts": true}, {"name": "whisper", "speech": true}]');
SELECT pg_temp.ok('a check that finds it again adds it as new: enabled, with nothing the admin set',
  (SELECT model_id <> :whisper AND enabled AND set_context IS NULL
   FROM connection_models(pg_temp.t('alex'), :pi) WHERE name = 'whisper'));

-- Changing and removing ------------------------------------------------------------------

SELECT pg_temp.refused('renaming to a name already taken',
  format($$SELECT update_connection(pg_temp.t('alex'), %s, 'pi', 'https://box.example.lan', NULL, 60, 300, NULL)$$, :box), 'name_taken');
SELECT pg_temp.refused('a member cannot change a connection',
  format($$SELECT update_connection(pg_temp.t('sam'), %s, 'box', 'https://box.example.lan', NULL, 60, 300, NULL)$$, :box), 'not_admin');
SELECT pg_temp.refused('a connection that does not exist',
  $$SELECT update_connection(pg_temp.t('alex'), -1, 'x', 'https://x.example.lan', NULL, 60, 300, NULL)$$, 'no_such_connection');
SELECT set_connection_key(pg_temp.t('alex'), :pi, '\x6e6577'::bytea, pg_temp.fp('\x6e6577'::bytea));
SELECT pg_temp.ok('the admin replaces a key',
  (SELECT api_key FROM connection_access(pg_temp.t('alex'), :pi)) = '\x6e6577'::bytea);
SELECT set_connection_key(pg_temp.t('alex'), :pi, NULL, pg_temp.fp(NULL));
SELECT pg_temp.ok('  and removes it',
  (SELECT api_key IS NULL FROM model_access(pg_temp.t('sam'), :qwen)));
SELECT pg_temp.refused('a member cannot read a connection for checking',
  format('SELECT connection_access(pg_temp.t(%L), %s)', 'sam', :pi), 'not_admin');
SELECT pg_temp.refused('a member cannot remove a connection',
  format('SELECT delete_connection(pg_temp.t(%L), %s)', 'sam', :pi), 'not_admin');
SELECT delete_connection(pg_temp.t('alex'), :pi);
SELECT pg_temp.ok('the admin removes a connection, and its models with it',
  NOT EXISTS (SELECT 1 FROM connections WHERE connection_id = :pi)
  AND NOT EXISTS (SELECT 1 FROM models WHERE connection_id = :pi));
SELECT pg_temp.ok('  so the members no longer see them',
  (SELECT array_agg(DISTINCT connection_name) FROM models(pg_temp.t('sam'))) = ARRAY['box']);

-- One's own connections ---------------------------------------------------------------

SELECT sign_up_password('kim', NULL, 'salt-kim', pg_temp.pw('kim'), pg_temp.t('kim'), '1 hour', '1 day');
SELECT account_id AS kim_id FROM accounts WHERE username = 'kim' \gset
SELECT pg_temp.ok('seeded: accounts may add their own connections', own_servers_open(pg_temp.t('sam')));
SELECT own_create_connection(pg_temp.t('sam'), 'box', 'http://sam-pi.example.lan:8080/v1', NULL, '\x6b6579'::bytea, pg_temp.fp('\x6b6579'::bytea), 60, 300)
  AS sam_box \gset
SELECT own_create_connection(pg_temp.t('kim'), 'box', 'http://kim-pi.example.lan:8080/v1', NULL, NULL, pg_temp.fp(NULL), 60, 300, 3) AS kim_box \gset
SELECT pg_temp.ok('a member adds a connection of their own, named as a household one and another member''s are',
  (SELECT array_agg(name) FROM own_connections(pg_temp.t('sam'))) = ARRAY['box']
  AND (SELECT connection_id FROM own_connections(pg_temp.t('kim'))) = :kim_box);
SELECT pg_temp.ok('  with requests at a time, when given',
  (SELECT requests_at_a_time FROM own_connections(pg_temp.t('kim'))) = 3
  AND (SELECT requests_at_a_time IS NULL FROM own_connections(pg_temp.t('sam'))));
SELECT pg_temp.refused('  but not requests at a time below 1',
  $$SELECT own_create_connection(pg_temp.t('sam'), 'other', 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300, -2)$$, 'requests_at_a_time_invalid');
SELECT pg_temp.refused('  but not twice under one name',
  $$SELECT own_create_connection(pg_temp.t('sam'), 'box', 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'name_taken');
SELECT pg_temp.refused('  nor with a name that is not one',
  $$SELECT own_create_connection(pg_temp.t('sam'), ' ', 'http://other.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$, 'name_invalid');
SELECT pg_temp.ok('the household''s list holds only the household''s',
  NOT EXISTS (SELECT 1 FROM admin_connections(pg_temp.t('alex')) WHERE connection_id IN (:sam_box, :kim_box)));
SELECT record_check(pg_temp.t('sam'), :sam_box, 'openai', NULL, '[{"name": "tiny", "chat": true, "context": 2048}]');
SELECT model_id AS tiny FROM connection_models(pg_temp.t('sam'), :sam_box) WHERE name = 'tiny' \gset
SELECT pg_temp.ok('its owner checks it and sees its models',
  (SELECT models_found = 1 AND has_key FROM managed_connection(pg_temp.t('sam'), :sam_box))
  AND (SELECT api_key = '\x6b6579'::bytea FROM connection_access(pg_temp.t('sam'), :sam_box)));
SELECT pg_temp.ok('the owner''s models follow the household''s in their list, marked as their own',
  (SELECT array_agg(connection_name || ':' || name || ':' || own ORDER BY ordinality)
   FROM models(pg_temp.t('sam')) WITH ORDINALITY) = ARRAY['box:m:false', 'box:n:false', 'box:tiny:true']);
SELECT pg_temp.ok('  and are in no one else''s',
  NOT EXISTS (SELECT 1 FROM models(pg_temp.t('kim')) WHERE model_id = :tiny)
  AND NOT EXISTS (SELECT 1 FROM models(pg_temp.t('alex')) WHERE model_id = :tiny));
SELECT pg_temp.ok('  and the owner may use them',
  (SELECT model_name = 'tiny' AND context = 2048 FROM model_access(pg_temp.t('sam'), :tiny)));
SELECT pg_temp.refused('another member cannot use them',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'kim', :tiny), 'no_such_model');
SELECT pg_temp.refused('  nor can the admin',
  format('SELECT model_access(pg_temp.t(%L), %s)', 'alex', :tiny), 'no_such_model');
SELECT pg_temp.refused('  nor start a conversation with one',
  format('SELECT create_conversation(pg_temp.t(%L), %L, %s)', 'kim', 'tiny talk', :tiny), 'no_such_model');
SELECT create_conversation(pg_temp.t('kim'), 'kim''s', NULL) AS kim_chat \gset
SELECT pg_temp.refused('  nor choose one for a conversation',
  format('SELECT set_conversation_model(pg_temp.t(%L), %s, %s)', 'kim', :kim_chat, :tiny), 'no_such_model');
SELECT pg_temp.passes('the owner starts a conversation with one',
  format('SELECT create_conversation(pg_temp.t(%L), %L, %s)', 'sam', 'tiny talk', :tiny));
SELECT pg_temp.refused('another member cannot see a member''s connection',
  format('SELECT managed_connection(pg_temp.t(%L), %s)', 'kim', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor its models',
  format('SELECT connection_models(pg_temp.t(%L), %s)', 'kim', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor read it for checking',
  format('SELECT connection_access(pg_temp.t(%L), %s)', 'kim', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor record a check of it',
  format($$SELECT record_check(pg_temp.t('kim'), %s, 'openai', NULL, '[]')$$, :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor change it',
  format($$SELECT update_connection(pg_temp.t('kim'), %s, 'x', 'http://x.example.lan', NULL, 60, 300, NULL)$$, :sam_box),
  'no_such_connection');
SELECT pg_temp.refused('  nor its key',
  format('SELECT set_connection_key(pg_temp.t(%L), %s, NULL, pg_temp.fp(NULL))', 'kim', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor remove it',
  format('SELECT delete_connection(pg_temp.t(%L), %s)', 'kim', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor set what its model does',
  format('SELECT set_model(pg_temp.t(%L), %s, NULL, NULL, NULL, 8)', 'kim', :tiny), 'no_such_model');
SELECT pg_temp.refused('  nor record a test of it',
  format('SELECT record_tests(pg_temp.t(%L), %s, true, NULL, NULL, NULL)', 'kim', :tiny), 'no_such_model');
SELECT pg_temp.refused('  nor turn it off',
  format('SELECT set_model_enabled(pg_temp.t(%L), %s, false)', 'kim', :tiny), 'no_such_model');
SELECT pg_temp.refused('  nor remove it',
  format('SELECT delete_model(pg_temp.t(%L), %s)', 'kim', :tiny), 'no_such_model');
SELECT pg_temp.refused('the admin cannot manage a member''s connection',
  format('SELECT connection_models(pg_temp.t(%L), %s)', 'alex', :sam_box), 'no_such_connection');
SELECT pg_temp.refused('  nor its models',
  format('SELECT set_model(pg_temp.t(%L), %s, NULL, NULL, NULL, 8)', 'alex', :tiny), 'no_such_model');
SELECT pg_temp.refused('a member still cannot manage the household''s',
  format('SELECT connection_models(pg_temp.t(%L), %s)', 'sam', :box), 'not_admin');
SELECT update_connection(pg_temp.t('sam'), :sam_box, 'mine', 'http://sam-pi.example.lan:8081/v1', 'openai', 30, 600, 2);
SELECT set_connection_key(pg_temp.t('sam'), :sam_box, NULL, pg_temp.fp(NULL));
SELECT set_model(pg_temp.t('sam'), :tiny, NULL, true, NULL, 1024);
SELECT record_tests(pg_temp.t('sam'), :tiny, NULL, false, NULL, NULL);
SELECT pg_temp.ok('the owner changes it, its requests at a time, its key, and what its model does',
  (SELECT name = 'mine' AND protocol = 'openai' AND NOT has_key AND answer_timeout = 600 AND requests_at_a_time = 2
   FROM managed_connection(pg_temp.t('sam'), :sam_box))
  AND (SELECT images AND NOT speech AND context = 1024 FROM model_access(pg_temp.t('sam'), :tiny)));
SELECT set_model_enabled(pg_temp.t('sam'), :tiny, false);
SELECT pg_temp.ok('  and turns its model off',
  NOT EXISTS (SELECT 1 FROM models(pg_temp.t('sam')) WHERE model_id = :tiny));
SELECT set_model_enabled(pg_temp.t('sam'), :tiny, true);
SELECT pg_temp.ok('the scheduled refresh checks it with the household''s',
  EXISTS (SELECT 1 FROM refresh_targets() WHERE connection_id = :sam_box));

SELECT pg_temp.ok('the admin sees every member''s connection, with its owner and its models',
  (SELECT array_agg(owner_username || ':' || name || ':' || base_url || ':' || array_to_string(models, ',')
                    ORDER BY owner_username)
   FROM admin_member_connections(pg_temp.t('alex')))
  = ARRAY['kim:box:http://kim-pi.example.lan:8080/v1:', 'sam:mine:http://sam-pi.example.lan:8081/v1:tiny']);
SELECT pg_temp.refused('  which a member cannot',
  format('SELECT admin_member_connections(pg_temp.t(%L))', 'sam'), 'not_admin');
SELECT pg_temp.refused('a member cannot remove another''s through it',
  format('SELECT admin_delete_member_connection(pg_temp.t(%L), %s)', 'sam', :kim_box), 'not_admin');
SELECT pg_temp.refused('the admin cannot remove a household connection through it',
  format('SELECT admin_delete_member_connection(pg_temp.t(%L), %s)', 'alex', :box), 'no_such_connection');
SELECT admin_delete_member_connection(pg_temp.t('alex'), :kim_box);
SELECT pg_temp.ok('the admin removes a member''s connection',
  NOT EXISTS (SELECT 1 FROM own_connections(pg_temp.t('kim'))));

SELECT admin_set_setting(pg_temp.t('alex'), 'allow_own_servers', 'false');
SELECT pg_temp.ok('with adding closed, a member is told so',
  NOT own_servers_open(pg_temp.t('sam')));
SELECT pg_temp.refused('  and cannot add a connection',
  $$SELECT own_create_connection(pg_temp.t('kim'), 'pi', 'http://kim-pi.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300)$$,
  'own_servers_closed');
SELECT pg_temp.refused('  nor try one',
  $$SELECT own_confirm(pg_temp.t('kim'))$$, 'own_servers_closed');
SELECT pg_temp.refused('  nor change one of their own',
  format($$SELECT update_connection(pg_temp.t('sam'), %s, 'mine', 'http://elsewhere.example.lan', NULL, 60, 300, NULL)$$,
         :sam_box), 'own_servers_closed');
SELECT record_check(pg_temp.t('sam'), :sam_box, 'openai', NULL, '[{"name": "tiny"}]');
SELECT pg_temp.ok('  but checks and uses the ones they have',
  (SELECT model_name = 'tiny' FROM model_access(pg_temp.t('sam'), :tiny)));
SELECT admin_set_setting(pg_temp.t('alex'), 'allow_own_servers', 'true');
SELECT pg_temp.passes('with adding open again, a member tries one',
  $$SELECT own_confirm(pg_temp.t('kim'))$$);

SELECT own_create_connection(pg_temp.t('kim'), 'pi', 'http://kim-pi.example.lan', NULL, NULL, pg_temp.fp(NULL), 60, 300) AS kim_pi \gset
SELECT admin_delete_account(pg_temp.t('alex'), :'kim_id');
SELECT pg_temp.ok('an account''s connections go with it',
  NOT EXISTS (SELECT 1 FROM connections WHERE connection_id = :kim_pi));

-- One key, one connection ------------------------------------------------------------

SELECT admin_create_connection(pg_temp.t('alex'), 'keyed', 'http://keyed.example.lan/v1', NULL, '\x01'::bytea,
                               pg_temp.fp('\x6b31'::bytea), 60, 300) AS keyed \gset
SELECT pg_temp.refused('a key a household connection has, given to another',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'again', 'http://again.example.lan/v1', NULL, '\x02'::bytea,
                                   pg_temp.fp('\x6b31'::bytea), 60, 300)$$, 'api_key_taken');
SELECT pg_temp.refused('  or to a member''s own, under another address',
  $$SELECT own_create_connection(pg_temp.t('sam'), 'again', 'http://elsewhere.example.lan/v1', NULL, '\x02'::bytea,
                                 pg_temp.fp('\x6b31'::bytea), 60, 300)$$, 'api_key_taken');
SELECT own_create_connection(pg_temp.t('sam'), 'samkey', 'http://sam.example.lan/v1', NULL, '\x03'::bytea,
                             pg_temp.fp('\x6b32'::bytea), 60, 300) AS samkey \gset
SELECT pg_temp.refused('a key a member''s own has, given to the household',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'again', 'http://again.example.lan/v1', NULL, '\x04'::bytea,
                                   pg_temp.fp('\x6b32'::bytea), 60, 300)$$, 'api_key_taken');
SELECT pg_temp.refused('  or as another connection''s new key',
  format($$SELECT set_connection_key(pg_temp.t('alex'), %s, '\x05'::bytea, pg_temp.fp('\x6b32'::bytea))$$, :keyed),
  'api_key_taken');
SELECT pg_temp.refused('a key without its fingerprint',
  format($$SELECT set_connection_key(pg_temp.t('alex'), %s, '\x05'::bytea, NULL)$$, :keyed),
  'api_key_fingerprint_invalid');
SELECT pg_temp.refused('  and a fingerprint without its key',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'again', 'http://again.example.lan/v1', NULL, NULL,
                                   pg_temp.fp('\x6b33'::bytea), 60, 300)$$, 'api_key_fingerprint_invalid');
SELECT pg_temp.passes('connections with no key are many',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'open', 'http://open.example.lan/v1', NULL, NULL, NULL, 60, 300)$$);
SELECT set_connection_key(pg_temp.t('alex'), :keyed, '\x06'::bytea, pg_temp.fp('\x6b34'::bytea));
SELECT pg_temp.passes('a key replaced is free for another connection',
  $$SELECT own_create_connection(pg_temp.t('sam'), 'freed', 'http://freed.example.lan/v1', NULL, '\x07'::bytea,
                                 pg_temp.fp('\x6b31'::bytea), 60, 300)$$);
SELECT delete_connection(pg_temp.t('sam'), :samkey);
SELECT pg_temp.passes('  and so is the key of a connection removed',
  $$SELECT admin_create_connection(pg_temp.t('alex'), 'again', 'http://again.example.lan/v1', NULL, '\x08'::bytea,
                                   pg_temp.fp('\x6b32'::bytea), 60, 300)$$);

ROLLBACK;
