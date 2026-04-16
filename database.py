import sqlite3
import json
import numpy as np
from sentence_transformers import SentenceTransformer

embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

def get_db_connection():
    conn = sqlite3.connect('app.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS documents (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, content TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS chunks (id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER, text TEXT, embedding TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS faqs (id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT)')
    
    default_settings = {
        'site_name': 'AI Chatbot',
        'site_details': 'Welcome to our company AI assistant.',
        'api_key': '',
        'model': 'gemini-2.5-flash',
        'temperature': '0.7',
        'top_p': '0.9',
        'max_tokens': '2048',
        'chunk_size': '1000',
        'is_published': '0',
        'total_input_tokens': '0',
        'total_output_tokens': '0',
        'total_tokens': '0'
    }
    for k, v in default_settings.items():
        conn.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', (k, v))
    conn.commit()
    conn.close()

def get_setting(key):
    conn = get_db_connection()
    val = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
    conn.close()
    return val['value'] if val else None

def set_setting(key, value):
    conn = get_db_connection()
    conn.execute('UPDATE settings SET value = ? WHERE key = ?', (value, key))
    conn.commit()
    conn.close()

def chunk_text(text, chunk_size):
    paragraphs = text.split('\n')
    chunks = []
    current_chunk = ""
    for p in paragraphs:
        p = p.strip()
        if not p: 
            continue
        if len(current_chunk) + len(p) <= int(chunk_size):
            current_chunk += p + "\n"
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = p + "\n"
    if current_chunk:
        chunks.append(current_chunk.strip())
    return chunks

def embed_text(text):
    return embedding_model.encode(text).tolist()

def cosine_similarity(v1, v2):
    if not len(v1) or not len(v2):
        return 0.0
    return np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2))

def search_chunks(query, top_k=3):
    query_emb = embedding_model.encode(query).tolist()
    conn = get_db_connection()
    chunks = conn.execute('''
        SELECT chunks.text, chunks.embedding, documents.filename 
        FROM chunks 
        JOIN documents ON chunks.document_id = documents.id
    ''').fetchall()
    conn.close()
    
    results = []
    for row in chunks:
        if not row['embedding']: 
            continue
        chunk_emb = np.array(json.loads(row['embedding']))
        sim = cosine_similarity(query_emb, chunk_emb)
        results.append((sim, row['text'], row['filename']))
    
    results.sort(key=lambda x: x[0], reverse=True)
    return [{'text': r[1], 'filename': r[2]} for r in results[:top_k]]