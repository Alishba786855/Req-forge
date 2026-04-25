import os
import re
import json
import requests
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from dotenv import load_dotenv
import io
import zipfile
from datetime import datetime

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"

def get_groq_api_key():
    api_key = os.getenv('GROQ_API_KEY')
    if api_key:
        return api_key
    return None

def call_groq(prompt, api_key, is_json_mode=True):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    request_body = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "max_tokens": 4096
    }
    
    if is_json_mode:
        request_body["response_format"] = {"type": "json_object"}
    
    try:
        response = requests.post(GROQ_API_URL, headers=headers, json=request_body, timeout=60)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        
        if is_json_mode:
            cleaned = re.sub(r'```json\s*', '', content)
            cleaned = re.sub(r'```\s*', '', cleaned)
            first_brace = cleaned.find('{')
            last_brace = cleaned.rfind('}')
            if first_brace != -1 and last_brace != -1:
                cleaned = cleaned[first_brace:last_brace + 1]
            return json.loads(cleaned)
        return content
    except requests.exceptions.RequestException as e:
        raise Exception(f"Groq API error: {str(e)}")
    except json.JSONDecodeError as e:
        raise Exception(f"Failed to parse AI response as JSON: {str(e)}")

@app.route('/api/generate', methods=['POST'])
def generate():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        requirements = data.get('requirements', '').strip()
        api_key = data.get('apiKey', '')
        lang = data.get('language', 'Python')
        project_type = data.get('projectType', 'Web Application')
        
        if not requirements:
            return jsonify({"error": "Requirements are required"}), 400
        
        if not api_key:
            api_key = get_groq_api_key()
            if not api_key:
                return jsonify({"error": "Groq API key is required"}), 400
        
        analysis_prompt = f"""You are a software architect. Analyze these requirements and return JSON exactly in this format:
{{
    "entities": ["Entity1", "Entity2"],
    "actors": ["Actor1", "Actor2"],
    "functionalRequirements": ["FR1", "FR2"],
    "modules": ["Module1", "Module2"],
    "features": ["Feature1", "Feature2"],
    "relationships": ["Relationship1", "Relationship2"],
    "summary": "Brief summary of the system"
}}

Requirements: {requirements}
"""
        
        analysis = call_groq(analysis_prompt, api_key, True)
        
        uml_prompt = f"""Generate Mermaid.js diagrams for a {project_type} system based on these requirements.
Return JSON exactly in this format:
{{
    "useCase": "flowchart LR\\n  User-->Login",
    "classDiagram": "classDiagram\\n  class User",
    "sequence": "sequenceDiagram\\n  User->>System: Action"
}}

System summary: {analysis.get('summary', requirements)}
Entities: {', '.join(analysis.get('entities', ['User', 'Product']))}
Actors: {', '.join(analysis.get('actors', ['User', 'Admin']))}
"""
        
        uml = call_groq(uml_prompt, api_key, True)
        
        erd_prompt = f"""Generate ERD diagram and SQL schema for these entities.
Return JSON exactly in this format:
{{
    "mermaid": "erDiagram\\n  USER ||--o{{ ORDER : places",
    "sql": "CREATE TABLE users (id INT PRIMARY KEY);\\nCREATE TABLE orders (id INT PRIMARY KEY, user_id INT);",
    "tables": [
        {{
            "name": "users",
            "columns": [
                {{"name": "id", "type": "INT", "key": "PK", "nullable": false}},
                {{"name": "name", "type": "VARCHAR(255)", "key": "", "nullable": false}}
            ]
        }}
    ]
}}

Entities: {', '.join(analysis.get('entities', ['User', 'Product', 'Order']))}
"""
        
        erd = call_groq(erd_prompt, api_key, True)
        
        code_prompt = f"""Generate a code skeleton for a {project_type} using {lang}.
Return JSON exactly in this format:
{{
    "folderStructure": "src/\\n├── models\\n├── routes\\n├── controllers\\n└── config",
    "models": "// Model code here",
    "routes": "// API routes here",
    "main": "// Main application entry point"
}}

System summary: {analysis.get('summary', requirements)}
Features: {', '.join(analysis.get('features', ['CRUD operations']))}
"""
        
        code = call_groq(code_prompt, api_key, True)
        
        explanation_prompt = f"""Write comprehensive explanations for this software system.
Return JSON exactly in this format:
{{
    "requirementInterpretation": "How the requirements were interpreted...",
    "architectureDecisions": "Key architectural decisions and why they were made...",
    "umlExplanation": "Explanation of the UML diagrams...",
    "erdExplanation": "Database design rationale...",
    "codeExplanation": "Code structure and organization...",
    "nextSteps": ["Step 1", "Step 2", "Step 3"]
}}

System summary: {analysis.get('summary', requirements)}
Project type: {project_type}
Language: {lang}
"""
        
        explanation = call_groq(explanation_prompt, api_key, True)
        
        return jsonify({
            "success": True,
            "analysis": analysis,
            "uml": uml,
            "erd": erd,
            "code": code,
            "explanation": explanation
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy", "timestamp": datetime.now().isoformat()})

@app.route('/api/download/zip', methods=['POST'])
def download_zip():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        code_data = data.get('code', {})
        lang = data.get('language', 'python')
        
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            if code_data.get('models'):
                zip_file.writestr(f'models.{get_file_extension(lang)}', code_data['models'])
            if code_data.get('routes'):
                zip_file.writestr(f'routes.{get_file_extension(lang)}', code_data['routes'])
            if code_data.get('main'):
                zip_file.writestr(f'main.{get_file_extension(lang)}', code_data['main'])
            if code_data.get('folderStructure'):
                zip_file.writestr('folder_structure.txt', code_data['folderStructure'])
            
            readme = f"""# Generated Project

## Project Structure
{code_data.get('folderStructure', 'No structure provided')}

## Generated Files
- models.{get_file_extension(lang)} - Data models
- routes.{get_file_extension(lang)} - API routes
- main.{get_file_extension(lang)} - Application entry point

Generated by ReqForge AI on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            zip_file.writestr('README.md', readme)
        
        zip_buffer.seek(0)
        return send_file(
            zip_buffer,
            mimetype='application/zip',
            as_attachment=True,
            download_name=f'reqforge_code_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip'
        )
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def get_file_extension(lang):
    ext_map = {
        'Python': 'py',
        'JavaScript': 'js',
        'TypeScript': 'ts',
        'Java': 'java',
        'C#': 'cs',
        'Go': 'go'
    }
    return ext_map.get(lang, 'txt')

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5001))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    
    print(f"🚀 ReqForge API Server starting...")
    print(f"📍 Running on http://localhost:{port}")
    print(f"🔧 Debug mode: {debug}")
    print(f"🔑 GROQ API Key loaded: {'Yes' if get_groq_api_key() else 'No'}")
    
    app.run(host='0.0.0.0', port=port, debug=debug)
