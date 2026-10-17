-- Connections to model servers, and the models each one serves. Included by
-- db/build_schema.sql after db/accounts.sql, whose helpers it uses, with the
-- app role's name as the psql variable app_user.
--
-- A connection belongs to the household, with no owner, or to the account that
-- owns it. Only an admin changes the household's, and every signed-in account
-- uses their models; only its owner changes and uses an account's own, which
-- an admin sees listed, without its key, and may remove. An account adds its
-- own while the setting allow_own_servers is true. The functions that act on
-- one connection or model act on a household one for an admin, and on one's
-- own; any other is refused as not existing. The scheduled refresh, which runs
-- with no session, checks every connection through the two refresh_
-- functions, the only ones here that act for no one. A connection's key
-- reaches the database encrypted by the backend with
-- connections.encryption_key, and leaves it only for the backend to decrypt;
-- it is never to be sent to a browser. Beside it is its fingerprint, which the
-- backend makes with the same secret: the same key gives the same one, so a
-- key is in one connection only, the household's or any account's.
--
-- What a model can do and its context window are kept three times: as the
-- server reported them at the last check, as whoever manages it set them, and
-- as testing found them. A value set wins, then the server's, then testing's;
-- NULL in all three means unknown. Whether a model's server counts a chat
-- request's tokens before it is sent is kept only as the last check found it.
--
-- Each connection has two timeouts, in seconds: how long to wait for its
-- server to accept a connection, and how long for each answer; and how many
-- requests the backend sends it at a time, NULL for as many as come.


-- Tables -------------------------------------------------------------------

CREATE TABLE connections (
  connection_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner text REFERENCES accounts ON DELETE CASCADE,
  name text NOT NULL
    CONSTRAINT name_invalid CHECK (
      btrim(name) <> '' AND length(name) <= 100 AND name !~ '[[:cntrl:]]'),
  base_url text NOT NULL
    CONSTRAINT base_url_invalid CHECK (
      base_url ~ '^https?://[^[:space:]]+$' AND length(base_url) <= 2000),
  protocol text CONSTRAINT protocol_invalid CHECK (protocol IN ('openai', 'ollama')),
  detected_protocol text
    CONSTRAINT detected_protocol_invalid CHECK (detected_protocol IN ('openai', 'ollama')),
  api_key bytea CONSTRAINT api_key_invalid CHECK (length(api_key) > 0),
  api_key_fingerprint bytea CONSTRAINT api_key_taken UNIQUE,
  connect_timeout integer NOT NULL CONSTRAINT connect_timeout_invalid CHECK (connect_timeout > 0),
  answer_timeout integer NOT NULL CONSTRAINT answer_timeout_invalid CHECK (answer_timeout > 0),
  requests_at_a_time integer CONSTRAINT requests_at_a_time_invalid CHECK (requests_at_a_time > 0),
  checked_at timestamptz,
  check_error text CONSTRAINT check_error_invalid CHECK (check_error <> '' AND length(check_error) <= 2000),
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT name_taken UNIQUE NULLS NOT DISTINCT (owner, name),
  CONSTRAINT api_key_fingerprint_invalid CHECK (
    (api_key IS NULL) = (api_key_fingerprint IS NULL) AND length(api_key_fingerprint) = 32)
);

CREATE TABLE models (
  model_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  connection_id bigint NOT NULL REFERENCES connections ON DELETE CASCADE,
  name text NOT NULL CONSTRAINT model_name_invalid CHECK (name <> '' AND length(name) <= 1000),
  present boolean NOT NULL DEFAULT true,
  enabled boolean NOT NULL DEFAULT true,
  reported_chat boolean,
  reported_images boolean,
  reported_speech boolean,
  reported_context integer,
  counts_tokens boolean NOT NULL DEFAULT false,
  set_chat boolean,
  set_images boolean,
  set_speech boolean,
  set_context integer,
  tested_chat boolean,
  tested_speech boolean,
  tested_images boolean,
  tested_context integer,
  tested_at timestamptz,
  first_seen_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT model_taken UNIQUE (connection_id, name),
  CONSTRAINT context_invalid CHECK (reported_context > 0 AND set_context > 0 AND tested_context > 0)
);


-- Helpers, not granted to the app role -------------------------------------

-- Refuses a connection id with no connection.
CREATE FUNCTION _connection_exists(p_connection_id bigint) RETURNS void
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM connections c WHERE c.connection_id = p_connection_id) THEN
    PERFORM _refuse('no_such_connection');
  END IF;
END
$$;

-- The connection P_CONNECTION_ID, when the account P_TOKEN_HASH acts for
-- manages it: a household connection for an admin, and one's own. Refuses
-- a member a household connection as not_admin, and any other as
-- no_such_connection.
CREATE FUNCTION _managed(p_token_hash bytea, p_connection_id bigint) RETURNS connections
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
  v_connection connections;
BEGIN
  v_me := _acting(p_token_hash, false);
  SELECT * INTO v_connection FROM connections c WHERE c.connection_id = p_connection_id;
  IF NOT FOUND OR v_connection.owner <> v_me.account_id THEN
    PERFORM _refuse('no_such_connection');
  END IF;
  IF v_connection.owner IS NULL AND v_me.role <> 'admin' THEN
    PERFORM _refuse('not_admin');
  END IF;
  RETURN v_connection;
END
$$;

-- The model P_MODEL_ID, when the account P_TOKEN_HASH acts for manages its
-- connection, as _managed says; refuses any other as no_such_model.
CREATE FUNCTION _managed_model(p_token_hash bytea, p_model_id bigint) RETURNS models
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
  v_model models;
  v_owner text;
BEGIN
  v_me := _acting(p_token_hash, false);
  SELECT m.* INTO v_model FROM models m WHERE m.model_id = p_model_id;
  IF NOT FOUND THEN
    PERFORM _refuse('no_such_model');
  END IF;
  SELECT c.owner INTO v_owner FROM connections c WHERE c.connection_id = v_model.connection_id;
  IF v_owner <> v_me.account_id THEN
    PERFORM _refuse('no_such_model');
  END IF;
  IF v_owner IS NULL AND v_me.role <> 'admin' THEN
    PERFORM _refuse('not_admin');
  END IF;
  RETURN v_model;
END
$$;

-- Whether accounts may add their own connections.
CREATE FUNCTION _own_servers_open() RETURNS boolean
LANGUAGE sql SET search_path = public, pg_temp AS $$
  SELECT _setting('allow_own_servers')::boolean
$$;

-- The connections P_OWNER owns, or the household's when it is NULL, by name,
-- with whether each has a key, its timeouts, its requests at a time, the
-- result of its last check, and how many models that check found.
CREATE FUNCTION _connection_rows(p_owner text)
RETURNS TABLE (
  connection_id bigint, name text, base_url text, protocol text, detected_protocol text,
  has_key boolean, connect_timeout integer, answer_timeout integer, requests_at_a_time integer,
  checked_at timestamptz, check_error text, models_found bigint, created_at timestamptz
)
LANGUAGE sql SET search_path = public, pg_temp AS $$
  SELECT c.connection_id, c.name, c.base_url, c.protocol, c.detected_protocol,
         c.api_key IS NOT NULL, c.connect_timeout, c.answer_timeout, c.requests_at_a_time, c.checked_at, c.check_error,
         (SELECT count(*) FROM models m WHERE m.connection_id = c.connection_id AND m.present),
         c.created_at
  FROM connections c
  WHERE c.owner IS NOT DISTINCT FROM p_owner
  ORDER BY c.name
$$;

-- Adds a connection that P_OWNER owns, or the household when it is NULL. A
-- protocol of NULL is detected at the check; a key of NULL, with its
-- fingerprint NULL, means the server takes none, and requests at a time of
-- NULL, as many as come. Refuses a key another connection has as
-- api_key_taken. Returns the connection's id.
CREATE FUNCTION _create_connection(
  p_owner text, p_name text, p_base_url text, p_protocol text, p_api_key bytea, p_api_key_fingerprint bytea,
  p_connect_timeout integer, p_answer_timeout integer, p_requests_at_a_time integer
) RETURNS bigint
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
  v_id bigint;
  v_constraint text;
  v_column text;
BEGIN
  INSERT INTO connections (owner, name, base_url, protocol, api_key, api_key_fingerprint, connect_timeout,
                           answer_timeout, requests_at_a_time)
    VALUES (p_owner, btrim(p_name), p_base_url, p_protocol, p_api_key, p_api_key_fingerprint, p_connect_timeout,
            p_answer_timeout, p_requests_at_a_time)
    RETURNING connection_id INTO v_id;
  RETURN v_id;
EXCEPTION
  WHEN unique_violation OR check_violation THEN
    GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
    PERFORM _refuse(v_constraint);
  WHEN not_null_violation THEN
    GET STACKED DIAGNOSTICS v_column = COLUMN_NAME;
    PERFORM _refuse(v_column || '_invalid');
END
$$;


-- Using the models -------------------------------------------------------------

-- The models the last checks found, on the household's connections and on
-- one's own, but those disabled, with whether each is on one's own, what each
-- can do and its context window: the value set where there is one, the
-- server's otherwise, what a test found where neither is, and NULL where none
-- is known. The household's come first.
CREATE FUNCTION models(p_token_hash bytea)
RETURNS TABLE (
  model_id bigint, name text, connection_id bigint, connection_name text, own boolean,
  chat boolean, images boolean, speech boolean, context integer
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
BEGIN
  v_me := _acting(p_token_hash, false);
  RETURN QUERY
    SELECT m.model_id, m.name, c.connection_id, c.name, c.owner IS NOT NULL,
           coalesce(m.set_chat, m.reported_chat, m.tested_chat),
           coalesce(m.set_images, m.reported_images, m.tested_images),
           coalesce(m.set_speech, m.reported_speech, m.tested_speech),
           coalesce(m.set_context, m.reported_context, m.tested_context)
    FROM models m JOIN connections c ON c.connection_id = m.connection_id
    WHERE m.present AND m.enabled AND (c.owner IS NULL OR c.owner = v_me.account_id)
    ORDER BY c.owner IS NOT NULL, c.name, m.name;
END
$$;
GRANT EXECUTE ON FUNCTION models(bytea) TO :"app_user";

-- What the backend needs to send a request to a model: its name on the server,
-- its window and whether it reads images and transcribes speech, as models()
-- gives them, whether its server counts tokens, its connection's id, base
-- URL, protocol, timeouts and requests at a time, and the connection's key,
-- still encrypted. The protocol is the one chosen, or else the one detected.
-- Refuses a model on another account's own connection as not existing, a
-- model the last check did not find or that is disabled, and one whose
-- protocol is not known yet.
CREATE FUNCTION model_access(p_token_hash bytea, p_model_id bigint)
RETURNS TABLE (
  model_name text, context integer, images boolean, speech boolean, counts_tokens boolean, connection_id bigint,
  base_url text, protocol text, api_key bytea, connect_timeout integer, answer_timeout integer,
  requests_at_a_time integer
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
  v_model models;
  v_connection connections;
BEGIN
  v_me := _acting(p_token_hash, false);
  SELECT * INTO v_model FROM models m WHERE m.model_id = p_model_id;
  IF NOT FOUND THEN
    PERFORM _refuse('no_such_model');
  END IF;
  SELECT * INTO v_connection FROM connections c WHERE c.connection_id = v_model.connection_id;
  IF v_connection.owner <> v_me.account_id THEN
    PERFORM _refuse('no_such_model');
  END IF;
  IF NOT v_model.present OR NOT v_model.enabled THEN
    PERFORM _refuse('model_unavailable');
  END IF;
  IF coalesce(v_connection.protocol, v_connection.detected_protocol) IS NULL THEN
    PERFORM _refuse('protocol_unknown');
  END IF;
  RETURN QUERY
    SELECT v_model.name, coalesce(v_model.set_context, v_model.reported_context, v_model.tested_context),
           coalesce(v_model.set_images, v_model.reported_images, v_model.tested_images),
           coalesce(v_model.set_speech, v_model.reported_speech, v_model.tested_speech), v_model.counts_tokens,
           v_connection.connection_id, v_connection.base_url,
           coalesce(v_connection.protocol, v_connection.detected_protocol), v_connection.api_key,
           v_connection.connect_timeout, v_connection.answer_timeout, v_connection.requests_at_a_time;
END
$$;
GRANT EXECUTE ON FUNCTION model_access(bytea, bigint) TO :"app_user";


-- The household's connections, for an admin ------------------------------------------

-- Refuses anyone but an active admin. Used by an endpoint that acts as the
-- admin outside the database, such as checking a connection not saved yet.
CREATE FUNCTION admin_confirm(p_token_hash bytea) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting_admin(p_token_hash);
END
$$;
GRANT EXECUTE ON FUNCTION admin_confirm(bytea) TO :"app_user";

-- The household's connections, as _connection_rows gives them.
CREATE FUNCTION admin_connections(p_token_hash bytea)
RETURNS TABLE (
  connection_id bigint, name text, base_url text, protocol text, detected_protocol text,
  has_key boolean, connect_timeout integer, answer_timeout integer, requests_at_a_time integer,
  checked_at timestamptz, check_error text, models_found bigint, created_at timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting_admin(p_token_hash);
  RETURN QUERY SELECT * FROM _connection_rows(NULL);
END
$$;
GRANT EXECUTE ON FUNCTION admin_connections(bytea) TO :"app_user";

-- Adds a household connection, as _create_connection does, with requests at a
-- time of NULL when they are not given. Returns its id.
CREATE FUNCTION admin_create_connection(
  p_token_hash bytea, p_name text, p_base_url text, p_protocol text, p_api_key bytea, p_api_key_fingerprint bytea,
  p_connect_timeout integer, p_answer_timeout integer, p_requests_at_a_time integer DEFAULT NULL
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting_admin(p_token_hash);
  RETURN _create_connection(NULL, p_name, p_base_url, p_protocol, p_api_key, p_api_key_fingerprint,
                            p_connect_timeout, p_answer_timeout, p_requests_at_a_time);
END
$$;
GRANT EXECUTE ON FUNCTION admin_create_connection(bytea, text, text, text, bytea, bytea, integer, integer, integer)
  TO :"app_user";

-- Every account's own connections, by owner and name: the owner's username,
-- the connection's name and base URL, and the names of the models its last
-- check found.
CREATE FUNCTION admin_member_connections(p_token_hash bytea)
RETURNS TABLE (connection_id bigint, owner_username text, name text, base_url text, models text[])
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting_admin(p_token_hash);
  RETURN QUERY
    SELECT c.connection_id, a.username, c.name, c.base_url,
           coalesce((SELECT array_agg(m.name ORDER BY m.name) FROM models m
                     WHERE m.connection_id = c.connection_id AND m.present), '{}')
    FROM connections c JOIN accounts a ON a.account_id = c.owner
    ORDER BY a.username, c.name;
END
$$;
GRANT EXECUTE ON FUNCTION admin_member_connections(bytea) TO :"app_user";

-- Removes an account's own connection and its models; refuses a household
-- connection, and an id with no connection, as no_such_connection.
CREATE FUNCTION admin_delete_member_connection(p_token_hash bytea, p_connection_id bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting_admin(p_token_hash);
  DELETE FROM connections c WHERE c.connection_id = p_connection_id AND c.owner IS NOT NULL;
  IF NOT FOUND THEN
    PERFORM _refuse('no_such_connection');
  END IF;
END
$$;
GRANT EXECUTE ON FUNCTION admin_delete_member_connection(bytea, bigint) TO :"app_user";


-- One's own connections ---------------------------------------------------------

-- Whether one may add one's own connections.
CREATE FUNCTION own_servers_open(p_token_hash bytea) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting(p_token_hash, false);
  RETURN _own_servers_open();
END
$$;
GRANT EXECUTE ON FUNCTION own_servers_open(bytea) TO :"app_user";

-- Refuses anyone while accounts may not add their own connections, as
-- own_servers_closed. Used by an endpoint that acts for one outside the
-- database, such as checking a connection not saved yet.
CREATE FUNCTION own_confirm(p_token_hash bytea) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _acting(p_token_hash, false);
  IF NOT _own_servers_open() THEN
    PERFORM _refuse('own_servers_closed');
  END IF;
END
$$;
GRANT EXECUTE ON FUNCTION own_confirm(bytea) TO :"app_user";

-- One's own connections, as _connection_rows gives them.
CREATE FUNCTION own_connections(p_token_hash bytea)
RETURNS TABLE (
  connection_id bigint, name text, base_url text, protocol text, detected_protocol text,
  has_key boolean, connect_timeout integer, answer_timeout integer, requests_at_a_time integer,
  checked_at timestamptz, check_error text, models_found bigint, created_at timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
BEGIN
  v_me := _acting(p_token_hash, false);
  RETURN QUERY SELECT * FROM _connection_rows(v_me.account_id);
END
$$;
GRANT EXECUTE ON FUNCTION own_connections(bytea) TO :"app_user";

-- Adds a connection of one's own, as _create_connection does, with requests at
-- a time of NULL when they are not given; refuses it as own_servers_closed
-- while accounts may not. Returns its id.
CREATE FUNCTION own_create_connection(
  p_token_hash bytea, p_name text, p_base_url text, p_protocol text, p_api_key bytea, p_api_key_fingerprint bytea,
  p_connect_timeout integer, p_answer_timeout integer, p_requests_at_a_time integer DEFAULT NULL
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_me accounts;
BEGIN
  v_me := _acting(p_token_hash, false);
  IF NOT _own_servers_open() THEN
    PERFORM _refuse('own_servers_closed');
  END IF;
  RETURN _create_connection(v_me.account_id, p_name, p_base_url, p_protocol, p_api_key, p_api_key_fingerprint,
                            p_connect_timeout, p_answer_timeout, p_requests_at_a_time);
END
$$;
GRANT EXECUTE ON FUNCTION own_create_connection(bytea, text, text, text, bytea, bytea, integer, integer, integer)
  TO :"app_user";


-- One connection, for whoever manages it ----------------------------------------

-- The connection, as _connection_rows gives it.
CREATE FUNCTION managed_connection(p_token_hash bytea, p_connection_id bigint)
RETURNS TABLE (
  connection_id bigint, name text, base_url text, protocol text, detected_protocol text,
  has_key boolean, connect_timeout integer, answer_timeout integer, requests_at_a_time integer,
  checked_at timestamptz, check_error text, models_found bigint, created_at timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_connection connections;
BEGIN
  v_connection := _managed(p_token_hash, p_connection_id);
  RETURN QUERY SELECT * FROM _connection_rows(v_connection.owner) r WHERE r.connection_id = p_connection_id;
END
$$;
GRANT EXECUTE ON FUNCTION managed_connection(bytea, bigint) TO :"app_user";

-- Every model of a connection that a check has found, now or before, by name,
-- whether it is enabled, with what the server reported, what was set, and what
-- a test found.
CREATE FUNCTION connection_models(p_token_hash bytea, p_connection_id bigint)
RETURNS TABLE (
  model_id bigint, name text, present boolean, enabled boolean,
  reported_chat boolean, reported_images boolean, reported_speech boolean, reported_context integer,
  set_chat boolean, set_images boolean, set_speech boolean, set_context integer,
  tested_chat boolean, tested_speech boolean, tested_images boolean, tested_context integer, tested_at timestamptz,
  first_seen_at timestamptz, last_seen_at timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed(p_token_hash, p_connection_id);
  RETURN QUERY
    SELECT m.model_id, m.name, m.present, m.enabled,
           m.reported_chat, m.reported_images, m.reported_speech, m.reported_context,
           m.set_chat, m.set_images, m.set_speech, m.set_context,
           m.tested_chat, m.tested_speech, m.tested_images, m.tested_context, m.tested_at,
           m.first_seen_at, m.last_seen_at
    FROM models m
    WHERE m.connection_id = p_connection_id
    ORDER BY m.name;
END
$$;
GRANT EXECUTE ON FUNCTION connection_models(bytea, bigint) TO :"app_user";

-- What the backend needs to check a connection and test its models: its base
-- URL, the protocol chosen and the one detected, its key, still encrypted, its
-- timeouts and its requests at a time.
CREATE FUNCTION connection_access(p_token_hash bytea, p_connection_id bigint)
RETURNS TABLE (
  base_url text, protocol text, detected_protocol text, api_key bytea,
  connect_timeout integer, answer_timeout integer, requests_at_a_time integer
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed(p_token_hash, p_connection_id);
  RETURN QUERY
    SELECT c.base_url, c.protocol, c.detected_protocol, c.api_key, c.connect_timeout, c.answer_timeout,
           c.requests_at_a_time
    FROM connections c
    WHERE c.connection_id = p_connection_id;
END
$$;
GRANT EXECUTE ON FUNCTION connection_access(bytea, bigint) TO :"app_user";

-- Changes a connection's name, base URL, protocol, timeouts and requests at a
-- time; refuses a change to one's own as own_servers_closed while accounts may
-- not add their own. Its key is changed with set_connection_key.
CREATE FUNCTION update_connection(
  p_token_hash bytea, p_connection_id bigint, p_name text, p_base_url text, p_protocol text,
  p_connect_timeout integer, p_answer_timeout integer, p_requests_at_a_time integer
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_connection connections;
  v_constraint text;
  v_column text;
BEGIN
  v_connection := _managed(p_token_hash, p_connection_id);
  IF v_connection.owner IS NOT NULL AND NOT _own_servers_open() THEN
    PERFORM _refuse('own_servers_closed');
  END IF;
  BEGIN
    UPDATE connections c
      SET name = btrim(p_name), base_url = p_base_url, protocol = p_protocol,
          connect_timeout = p_connect_timeout, answer_timeout = p_answer_timeout,
          requests_at_a_time = p_requests_at_a_time
      WHERE c.connection_id = p_connection_id;
  EXCEPTION
    WHEN unique_violation OR check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
    WHEN not_null_violation THEN
      GET STACKED DIAGNOSTICS v_column = COLUMN_NAME;
      PERFORM _refuse(v_column || '_invalid');
  END;
END
$$;
GRANT EXECUTE ON FUNCTION update_connection(bytea, bigint, text, text, text, integer, integer, integer)
  TO :"app_user";

-- Replaces a connection's key, encrypted, with its fingerprint; NULL for both
-- removes it. Refuses a key another connection has as api_key_taken.
CREATE FUNCTION set_connection_key(p_token_hash bytea, p_connection_id bigint, p_api_key bytea,
                                   p_api_key_fingerprint bytea)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_constraint text;
BEGIN
  PERFORM _managed(p_token_hash, p_connection_id);
  BEGIN
    UPDATE connections c SET api_key = p_api_key, api_key_fingerprint = p_api_key_fingerprint
      WHERE c.connection_id = p_connection_id;
  EXCEPTION
    WHEN unique_violation OR check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
  END;
END
$$;
GRANT EXECUTE ON FUNCTION set_connection_key(bytea, bigint, bytea, bytea) TO :"app_user";

-- Removes a connection and its models.
CREATE FUNCTION delete_connection(p_token_hash bytea, p_connection_id bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed(p_token_hash, p_connection_id);
  DELETE FROM connections c WHERE c.connection_id = p_connection_id;
END
$$;
GRANT EXECUTE ON FUNCTION delete_connection(bytea, bigint) TO :"app_user";

-- Records the result of checking a connection; a helper, not granted to the
-- app role. With P_ERROR NULL the check succeeded: P_DETECTED is the protocol
-- detected, NULL when none was, and P_MODELS is what the server reported, a
-- JSON array of objects with "name", and optionally "chat", "images" and
-- "speech", true or false, "context", a number of tokens, and "counts", true
-- when the server counts tokens, false when absent. The models in it are
-- marked found, with what was reported, a value not reported keeping the one
-- reported before; the connection's other models are marked not found, and
-- keep what was set. With P_ERROR given, the check failed, and only the
-- error is recorded.
CREATE FUNCTION _record_check(
  p_connection_id bigint, p_detected text, p_error text, p_models jsonb
) RETURNS void
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
  v_constraint text;
BEGIN
  PERFORM _connection_exists(p_connection_id);
  BEGIN
    IF p_error IS NOT NULL THEN
      UPDATE connections c SET checked_at = now(), check_error = p_error
        WHERE c.connection_id = p_connection_id;
      RETURN;
    END IF;
    UPDATE connections c SET checked_at = now(), check_error = NULL, detected_protocol = p_detected
      WHERE c.connection_id = p_connection_id;
  EXCEPTION
    WHEN check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
  END;

  IF p_models IS NULL OR jsonb_typeof(p_models) <> 'array'
     OR EXISTS (SELECT 1 FROM jsonb_array_elements(p_models) e
                WHERE jsonb_typeof(e) <> 'object'
                   OR jsonb_typeof(e -> 'name') IS DISTINCT FROM 'string'
                   OR e ->> 'name' = '')
     OR (SELECT count(*) <> count(DISTINCT e ->> 'name') FROM jsonb_array_elements(p_models) e) THEN
    PERFORM _refuse('models_invalid');
  END IF;

  BEGIN
    INSERT INTO models AS m (connection_id, name, reported_chat, reported_images, reported_speech,
                             reported_context, counts_tokens)
      SELECT p_connection_id, r.name, r.chat, r.images, r.speech, r.context, coalesce(r.counts, false)
      FROM jsonb_to_recordset(p_models) AS r(name text, chat boolean, images boolean, speech boolean,
                                             context integer, counts boolean)
    ON CONFLICT ON CONSTRAINT model_taken DO UPDATE
      SET present = true, last_seen_at = now(),
          reported_chat = coalesce(excluded.reported_chat, m.reported_chat),
          reported_images = coalesce(excluded.reported_images, m.reported_images),
          reported_speech = coalesce(excluded.reported_speech, m.reported_speech),
          reported_context = coalesce(excluded.reported_context, m.reported_context),
          counts_tokens = excluded.counts_tokens;
  EXCEPTION
    WHEN invalid_text_representation OR numeric_value_out_of_range OR datatype_mismatch THEN
      PERFORM _refuse('models_invalid');
    WHEN check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
  END;

  UPDATE models m SET present = false
    WHERE m.connection_id = p_connection_id AND m.present
      AND m.name NOT IN (SELECT e ->> 'name' FROM jsonb_array_elements(p_models) e);
END
$$;

-- Records the result of a check run by whoever manages the connection, as
-- _record_check does.
CREATE FUNCTION record_check(
  p_token_hash bytea, p_connection_id bigint, p_detected text, p_error text, p_models jsonb
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed(p_token_hash, p_connection_id);
  PERFORM _record_check(p_connection_id, p_detected, p_error, p_models);
END
$$;
GRANT EXECUTE ON FUNCTION record_check(bytea, bigint, text, text, jsonb) TO :"app_user";

-- Sets what a model can do and its context window, as whoever manages its
-- connection knows them. NULL follows what the server reported.
CREATE FUNCTION set_model(
  p_token_hash bytea, p_model_id bigint,
  p_chat boolean, p_images boolean, p_speech boolean, p_context integer
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_constraint text;
BEGIN
  PERFORM _managed_model(p_token_hash, p_model_id);
  BEGIN
    UPDATE models m
      SET set_chat = p_chat, set_images = p_images, set_speech = p_speech, set_context = p_context
      WHERE m.model_id = p_model_id;
  EXCEPTION
    WHEN check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
  END;
END
$$;
GRANT EXECUTE ON FUNCTION set_model(bytea, bigint, boolean, boolean, boolean, integer) TO :"app_user";

-- Records what testing a model found, whether it chats, whether it
-- transcribes, whether it reads images and its context window, and when; a
-- value of NULL leaves what was recorded before. Refuses a window that is not
-- a positive number of tokens.
CREATE FUNCTION record_tests(p_token_hash bytea, p_model_id bigint, p_chat boolean, p_speech boolean,
                                   p_images boolean, p_context integer)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_constraint text;
BEGIN
  PERFORM _managed_model(p_token_hash, p_model_id);
  BEGIN
    UPDATE models m
      SET tested_chat = coalesce(p_chat, m.tested_chat), tested_speech = coalesce(p_speech, m.tested_speech),
          tested_images = coalesce(p_images, m.tested_images),
          tested_context = coalesce(p_context, m.tested_context), tested_at = now()
      WHERE m.model_id = p_model_id;
  EXCEPTION
    WHEN check_violation THEN
      GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
      PERFORM _refuse(v_constraint);
  END;
END
$$;
GRANT EXECUTE ON FUNCTION record_tests(bytea, bigint, boolean, boolean, boolean, integer) TO :"app_user";

-- Enables a model, or disables it: a disabled model is in no one's list of
-- models, and no request is sent to it.
CREATE FUNCTION set_model_enabled(p_token_hash bytea, p_model_id bigint, p_enabled boolean)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed_model(p_token_hash, p_model_id);
  UPDATE models m SET enabled = p_enabled WHERE m.model_id = p_model_id;
END
$$;
GRANT EXECUTE ON FUNCTION set_model_enabled(bytea, bigint, boolean) TO :"app_user";

-- Removes a model, with what was set and what a test found. The
-- conversations and messages that name it keep its name and lose it as their
-- model. A later check that finds it adds it again, as new.
CREATE FUNCTION delete_model(p_token_hash bytea, p_model_id bigint)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _managed_model(p_token_hash, p_model_id);
  DELETE FROM models m WHERE m.model_id = p_model_id;
END
$$;
GRANT EXECUTE ON FUNCTION delete_model(bytea, bigint) TO :"app_user";


-- The scheduled refresh -----------------------------------------------------------------

-- Every connection, the household's and accounts' own, by id, with what the
-- scheduled refresh needs to check it: its base URL, the protocol chosen and
-- the one detected, its key, still encrypted, and its timeouts.
CREATE FUNCTION refresh_targets()
RETURNS TABLE (
  connection_id bigint, base_url text, protocol text, detected_protocol text, api_key bytea,
  connect_timeout integer, answer_timeout integer
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT c.connection_id, c.base_url, c.protocol, c.detected_protocol, c.api_key,
         c.connect_timeout, c.answer_timeout
  FROM connections c
  ORDER BY c.connection_id
$$;
GRANT EXECUTE ON FUNCTION refresh_targets() TO :"app_user";

-- Records the result of a check the scheduled refresh ran, as _record_check
-- does.
CREATE FUNCTION refresh_record_check(
  p_connection_id bigint, p_detected text, p_error text, p_models jsonb
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM _record_check(p_connection_id, p_detected, p_error, p_models);
END
$$;
GRANT EXECUTE ON FUNCTION refresh_record_check(bigint, text, text, jsonb) TO :"app_user";
