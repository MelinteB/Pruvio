-- Core database only; additive private split-bill chat.
CREATE TABLE IF NOT EXISTS public.bill_chat_messages_v7201 (
 id SERIAL PRIMARY KEY,
 session_id INTEGER NOT NULL REFERENCES public.split_bill_sessions(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
 body TEXT NOT NULL CHECK (char_length(body) BETWEEN 1 AND 1200),
 created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')
);
CREATE INDEX IF NOT EXISTS ix_bill_chat_v7201_session_id ON public.bill_chat_messages_v7201(session_id,id);
