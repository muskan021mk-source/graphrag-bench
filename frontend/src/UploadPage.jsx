export default function UploadPage({ name, progress, error, onFile }) {
  return (
    <section className="chat">
      <div className="hero">
        <div className={`orb ${progress ? "spin" : ""}`} />
        <h1>Hello, <span>{name}</span><br />{progress ? "Reading your document" : "Upload a document to start"}</h1>
        {progress ? (
          <p role="status">{progress}<br />Large files can take several minutes.</p>
        ) : (
          <label className="drop">
            <strong>Choose a PDF or text file</strong>
            <small>One chat holds one document. Up to 20 MB.</small>
            <input type="file" accept=".pdf,.txt,.md"
                   onChange={(e) => { onFile(e.target.files[0]); e.target.value = ""; }} />
          </label>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </section>
  );
}
