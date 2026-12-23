import sys
sys.path.insert(0, "src")
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network
from pipeline import add_document, answer, graph_edges

st.set_page_config(page_title="GraphRAG Document Q&A", layout="wide")
st.title("GraphRAG Document Q&A")
st.caption("Upload a document, and ask questions whose answers are spread across it.")

with st.sidebar:
    st.header("1. Upload")
    f = st.file_uploader("PDF or text file", type=["pdf", "txt", "md"])
    if f and st.button("Process document", type="primary"):
        box = st.status("Processing...", expanded=True)
        try:
            st.session_state.doc_id = add_document(f.getvalue(), f.name, log=box.write)
            st.session_state.doc_name = f.name
            box.update(label="Document ready", state="complete")
        except Exception as e:
            box.update(label=f"Failed: {e}", state="error")
    st.header("2. Retrieval mode")
    mode = st.radio("Mode", ["graph", "vector"],
                    help="Graph = vector search plus chunks linked through shared entities. "
                         "Vector = plain similarity search with the same number of chunks.")
    if "doc_id" in st.session_state:
        st.success(f"Active: {st.session_state.doc_name}")


def draw(doc_id, chunks):
    cids = [c["cid"] for c in chunks]
    via = {c["cid"]: c["via"] for c in chunks}
    net = Network(height="380px", width="100%", bgcolor="#0e1117", font_color="white")
    for c in cids:
        net.add_node(f"c{c}", label=f"Section {c + 1}", shape="box",
                     color="#2e86de" if via[c] == "vector" else "#e67e22")
    seen = set()
    for c, ent in graph_edges(doc_id, cids):
        if ent not in seen:
            net.add_node(f"e{ent}", label=ent, color="#27ae60")
            seen.add(ent)
        net.add_edge(f"c{c}", f"e{ent}")
    components.html(net.generate_html(), height=400)


if "doc_id" not in st.session_state:
    st.info("Upload and process a document in the sidebar to start.")
else:
    q = st.chat_input("Ask a question about your document")
    if q:
        st.chat_message("user").write(q)
        with st.chat_message("assistant"):
            with st.spinner("Searching..."):
                ans, chunks = answer(st.session_state.doc_id, q, mode)
            st.write(ans)
            n_graph = sum(c["via"] != "vector" for c in chunks)
            st.caption(f"Mode: {mode} | {len(chunks)} chunks used | "
                       f"{n_graph} added through graph links")
            with st.expander("Sources"):
                for c in chunks:
                    st.markdown(f"**Section {c['cid'] + 1}** ({c['via']})")
                    st.write(c["text"])
            with st.expander("Graph used (blue = vector, orange = graph link, green = entity)"):
                draw(st.session_state.doc_id, chunks)