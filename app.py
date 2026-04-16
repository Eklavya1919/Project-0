import os
import json
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import google.generativeai as genai
import PyPDF2
import docx
from database import init_db, get_db_connection, get_setting, set_setting, chunk_text, embed_text, search_chunks

app = Flask(__name__)
app.secret_key = 'super_secret_admin_key'
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

init_db()

def extract_text_from_file(filepath, filename):
    text = ""
    if filename.endswith('.txt'):
        with open(filepath, 'r', encoding='utf-8') as f:
            text = f.read()
    elif filename.endswith('.pdf'):
        with open(filepath, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                text += page.extract_text() + "\n"
    elif filename.endswith('.docx'):
        doc = docx.Document(filepath)
        for para in doc.paragraphs:
            text += para.text + "\n"
    return text

@app.before_request
def require_login():
    allowed_routes = ['login', 'index', 'api_chat']
    if request.endpoint and request.endpoint not in allowed_routes and 'static' not in request.endpoint:
        if not session.get('logged_in'):
            return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form['username'] == 'admin' and request.form['password'] == 'admin':
            session['logged_in'] = True
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/admin/dashboard', methods=['GET', 'POST'])
def dashboard():
    if request.method == 'POST':
        set_setting('site_name', request.form['site_name'])
        set_setting('site_details', request.form['site_details'])
        set_setting('is_published', '1' if 'is_published' in request.form else '0')
        return redirect(url_for('dashboard'))
    
    settings = {
        'site_name': get_setting('site_name'),
        'site_details': get_setting('site_details'),
        'is_published': get_setting('is_published'),
        'total_input_tokens': get_setting('total_input_tokens'),
        'total_output_tokens': get_setting('total_output_tokens'),
        'total_tokens': get_setting('total_tokens')
    }
    return render_template('dashboard.html', settings=settings)

@app.route('/admin/ai_settings', methods=['GET', 'POST'])
def ai_settings():
    if request.method == 'POST':
        set_setting('api_key', request.form['api_key'])
        set_setting('model', request.form['model'])
        set_setting('temperature', request.form['temperature'])
        set_setting('top_p', request.form['top_p'])
        set_setting('max_tokens', request.form['max_tokens'])
        return redirect(url_for('ai_settings'))
    
    settings = {
        'api_key': get_setting('api_key'),
        'model': get_setting('model'),
        'temperature': get_setting('temperature'),
        'top_p': get_setting('top_p'),
        'max_tokens': get_setting('max_tokens')
    }
    return render_template('ai_settings.html', settings=settings)

@app.route('/admin/rag', methods=['GET', 'POST'])
def rag_manage():
    if request.method == 'POST':
        if 'chunk_size' in request.form:
            set_setting('chunk_size', request.form['chunk_size'])
            
        file = request.files.get('document')
        if file and file.filename:
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
            file.save(filepath)
            content = extract_text_from_file(filepath, file.filename)
            
            conn = get_db_connection()
            cursor = conn.execute('INSERT INTO documents (filename, content) VALUES (?, ?)', (file.filename, content))
            doc_id = cursor.lastrowid
            
            chunk_size = get_setting('chunk_size')
            chunks = chunk_text(content, chunk_size)
            
            for c in chunks:
                emb = embed_text(c)
                conn.execute('INSERT INTO chunks (document_id, text, embedding) VALUES (?, ?, ?)', 
                             (doc_id, c, json.dumps(emb)))
            
            conn.commit()
            conn.close()
            
        return redirect(url_for('rag_manage'))

    conn = get_db_connection()
    documents_raw = conn.execute('SELECT id, filename FROM documents').fetchall()
    chunks_raw = conn.execute('SELECT id, document_id, text FROM chunks').fetchall()
    conn.close()

    documents = []
    for d in documents_raw:
        doc_dict = dict(d)
        doc_dict['chunks'] = [dict(c) for c in chunks_raw if c['document_id'] == d['id']]
        documents.append(doc_dict)

    chunk_size = get_setting('chunk_size')
    return render_template('rag_manage.html', documents=documents, chunk_size=chunk_size)

@app.route('/admin/rag/delete/<int:doc_id>')
def delete_document(doc_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM documents WHERE id = ?', (doc_id,))
    conn.execute('DELETE FROM chunks WHERE document_id = ?', (doc_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('rag_manage'))

@app.route('/admin/rag/chunk_delete/<int:chunk_id>')
def delete_chunk(chunk_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM chunks WHERE id = ?', (chunk_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('rag_manage'))

@app.route('/admin/faqs', methods=['GET', 'POST'])
def faqs_manage():
    conn = get_db_connection()
    if request.method == 'POST':
        question = request.form['question']
        answer = request.form['answer']
        if question and answer:
            conn.execute('INSERT INTO faqs (question, answer) VALUES (?, ?)', (question, answer))
            conn.commit()
        return redirect(url_for('faqs_manage'))
        
    faqs = conn.execute('SELECT id, question, answer FROM faqs').fetchall()
    conn.close()
    return render_template('faqs.html', faqs=faqs)

@app.route('/admin/faqs/delete/<int:faq_id>')
def delete_faq(faq_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM faqs WHERE id = ?', (faq_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('faqs_manage'))

@app.route('/admin/playground')
def playground():
    return render_template('playground.html')

@app.route('/')
def index():
    if get_setting('is_published') != '1':
        return "Chatbot is currently offline.", 403
    return render_template('index.html', site_name=get_setting('site_name'), site_details=get_setting('site_details'))

@app.route('/api/chat', methods=['POST'])
def api_chat():
    data = request.json
    query = data.get('query', '')
    if not query:
        return jsonify({'error': 'Empty query'}), 400

    api_key = get_setting('api_key')
    if not api_key:
        return jsonify({'response': 'API Key not configured.'})

    genai.configure(api_key=api_key)
    model_name = get_setting('model')
    temp = float(get_setting('temperature'))
    top_p = float(get_setting('top_p'))
    max_tokens = int(get_setting('max_tokens'))

    context_results = search_chunks(query)
    context_text = "\n\n".join([c['text'] for c in context_results])
    sources = list(set([c['filename'] for c in context_results]))

    conn = get_db_connection()
    faqs = conn.execute('SELECT question, answer FROM faqs').fetchall()
    conn.close()
    faq_text = "\n".join([f"Q: {f['question']}\nA: {f['answer']}" for f in faqs])

    prompt = f"Custom Rules/FAQs:\n{faq_text}\n\nDocument Context:\n{context_text}\n\nQuestion: {query}\nAnswer based only on the context and rules provided."
    
    model = genai.GenerativeModel(model_name)
    response = model.generate_content(
        prompt,
        generation_config=genai.types.GenerationConfig(
            temperature=temp,
            top_p=top_p,
            max_output_tokens=max_tokens
        )
    )

    try:
        in_tokens = response.usage_metadata.prompt_token_count
        out_tokens = response.usage_metadata.candidates_token_count
        tot_tokens = response.usage_metadata.total_token_count

        current_in = int(get_setting('total_input_tokens') or 0)
        current_out = int(get_setting('total_output_tokens') or 0)
        current_tot = int(get_setting('total_tokens') or 0)

        set_setting('total_input_tokens', str(current_in + in_tokens))
        set_setting('total_output_tokens', str(current_out + out_tokens))
        set_setting('total_tokens', str(current_tot + tot_tokens))
    except:
        pass
    
    return jsonify({'response': response.text, 'sources': sources})

if __name__ == '__main__':
    app.run(debug=True, port=5000)