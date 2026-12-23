import sys, uuid
sys.path.insert(0, "src")
import streamlit as st

st.set_page_config(page_title="GraphRAG Document Q&A", layout="wide")
st.title("GraphRAG Document Q&A")
state = st.session_state

try:
    import db
    from pipeline import add_document, delete_document, answer
    import llm
    llm.MAX_TRIES = 3          # show an error instead of loading forever
except Exception as e:
    st.error(f"The app could not start. Check that Docker (Neo4j, Qdrant) is running. Details: {e}")
    st.stop()

# ---------- login / signup ----------
if "user" not in state:
    tab_in, tab_up = st.tabs(["Log in", "Sign up"])
    with tab_in, st.form("login"):
        u = st.text_input("Email or username").strip()
        u = u.lower() if "@" in u else u      # old usernames still work
        p = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            if db.login(u, p):
                state.user = u
                st.rerun()
            st.error("Wrong email, username or password.")
    with tab_up, st.form("signup"):
        u = st.text_input("Email").strip().lower()
        p = st.text_input("Choose a password (8+ characters)", type="password")
        if st.form_submit_button("Create account"):
            if db.signup(u, p):
                st.success("Account created. Now log in.")
            else:
                st.error("Invalid email, email already used, or password too short.")
    st.stop()

# ---------- sidebar: new chat, old chats ----------
mine = dict(db.chats(state.user))          # only this user's chats
with st.sidebar:
    st.write(f"Logged in as **{state.user}**")
    if st.button("Log out"):
        state.clear()
        st.rerun()

    st.header("New chat")
    f = st.file_uploader("PDF or text file", type=["pdf", "txt", "md"],
                         key=f"up{state.get('up', 0)}")
    if f and st.button("Process document", type="primary"):
        chat_id = uuid.uuid4().hex[:12]
        box = st.status("Processing...", expanded=True)
        try:
            add_document(f.getvalue(), f.name, chat_id, log=box.write)
            try:
                db.new_chat(chat_id, state.user, f.name)
            except Exception:
                delete_document(chat_id)     # no orphaned data
                raise
        except Exception as e:
            box.update(label=f"Failed: {e}", state="error")
        else:
            state.chat = chat_id
            state.up = state.get("up", 0) + 1      # empties the upload box
            st.rerun()

    st.header("Your chats")
    for cid, pdf in mine.items():
        mark = "▶ " if cid == state.get("chat") else ""
        if st.button(mark + pdf, key=cid):
            state.chat = cid
            st.rerun()

    mode = st.radio("Retrieval mode", ["graph", "vector"])

# ---------- the open chat ----------
chat = state.get("chat")
if chat not in mine:
    st.info("Upload a document, or open one of your chats.")
    st.stop()

left, right = st.columns([4, 1])
left.subheader(mine[chat])
with right.popover("Delete chat"):
    st.write("This removes the chat and its document.")
    if st.button("Yes, delete"):
        try:
            delete_document(chat)
            db.delete_chat(chat, state.user)
        except Exception as e:
            st.error(f"Could not delete: {e}")
        else:
            del state.chat
            st.rerun()


def show(role, text, sources):
    with st.chat_message(role):
        st.write(text)
        if sources:
            with st.expander("Sources"):
                for c in sources:
                    st.markdown(f"**Section {c['cid'] + 1}** ({c['via']})")
                    st.write(c["text"])


for role, text, sources in db.messages(chat):
    show(role, text, sources)

q = st.chat_input("Ask a question about this document")
if q:
    show("user", q, [])
    try:
        with st.spinner("Searching..."):
            ans, chunks = answer(chat, q, mode)
        db.add_message(chat, "user", q)          # saved only when an answer exists
        db.add_message(chat, "assistant", ans, chunks)
    except Exception as e:
        st.error(f"Could not answer: {e}")
    else:
        show("assistant", ans, chunks)