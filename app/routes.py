import csv
import io
import os
import uuid

from flask import Response, jsonify, render_template, request, current_app
from app import app
from .services import chatbot_logic, fuseki_manager, validation_engine


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/validate', methods=['POST'])
def validate_ifc_model():
    if 'ifc_file' not in request.files:
        return jsonify({"error": "Nenhum ficheiro enviado."}), 400
    file = request.files['ifc_file']
    if file.filename == '' or not file.filename.lower().endswith('.ifc'):
        return jsonify({"error": "Ficheiro inválido. Apenas .ifc é suportado."}), 400

    filename = str(uuid.uuid4()) + '.ifc'
    ifc_file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
    try:
        file.save(ifc_file_path)
        validation_results = validation_engine.validate_model(ifc_file_path)
        entities_3d = validation_engine.extract_3d_elements(ifc_file_path)
        rdf_graph = fuseki_manager.convert_ifc_to_rdf(ifc_file_path)
        if not rdf_graph or not fuseki_manager.upload_to_fuseki(rdf_graph):
            validation_results.append({"type": "ERRO", "message": "Falha ao carregar modelo no motor de consulta."})
            return jsonify({"validation": validation_results, "model3d": entities_3d}), 500
        return jsonify({"validation": validation_results, "model3d": entities_3d})
    except Exception as e:
        current_app.logger.error(f"ERRO CRÍTICO: {e}", exc_info=True)
        return jsonify({"error": "Ocorreu um erro inesperado no servidor."}), 500
    finally:
        if os.path.exists(ifc_file_path):
            os.remove(ifc_file_path)


@app.route('/ask', methods=['POST'])
def ask_chatbot():
    data = request.get_json()
    if not data or 'question' not in data:
        return jsonify({"error": "Pergunta não fornecida."}), 400
    return jsonify(chatbot_logic.process_user_question(data['question']))


@app.route('/ontology-summary')
def get_ontology_summary():
    try:
        return jsonify(fuseki_manager.get_ontology_summary())
    except Exception as e:
        current_app.logger.error(f"Erro ao buscar resumo da ontologia: {e}", exc_info=True)
        return jsonify({"error": "Não foi possível obter os dados da ontologia."}), 500


@app.route('/api/expand-graph', methods=['POST'])
def expand_graph():
    data = request.get_json()
    if not data or 'node_uri' not in data:
        return jsonify({"error": "URI do nó não fornecido."}), 400
    try:
        return jsonify(chatbot_logic.get_graph_for_node(data['node_uri']))
    except Exception as e:
        current_app.logger.error(f"Erro ao focar no nó do grafo: {e}", exc_info=True)
        return jsonify({"error": "Não foi possível obter os dados de foco do nó."}), 500


@app.route('/api/full-graph')
def full_graph():
    try:
        return jsonify(chatbot_logic.get_full_graph())
    except Exception as e:
        current_app.logger.error(f"Erro ao buscar o grafo completo: {e}", exc_info=True)
        return jsonify({"error": "Não foi possível gerar o grafo completo."}), 500


@app.route('/api/export/csv', methods=['POST'])
def export_csv():
    data = request.get_json()
    if not data or 'results' not in data:
        return jsonify({"error": "Dados não fornecidos."}), 400

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Tipo', 'Severidade', 'Elemento', 'Mensagem', 'Sugestão IA'])
    for item in data['results']:
        t = item.get('type', '')
        if t == 'RESUMO':
            c = item.get('counts', {})
            writer.writerow(['RESUMO', '', '', f"Total: {item.get('total',0)} | CRITICO: {c.get('CRITICO',0)} | AVISO: {c.get('AVISO',0)} | INFO: {c.get('INFO',0)}", ''])
        elif t == 'SUCESSO':
            writer.writerow(['SUCESSO', '', '', item.get('message', ''), ''])
        elif t == 'CONFLITO':
            writer.writerow([
                t,
                item.get('severity', ''),
                item.get('element', ''),
                item.get('message', ''),
                item.get('suggestion_llm', '') or '',
            ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=relatorio_validacao.csv'},
    )


@app.route('/api/export/pdf', methods=['POST'])
def export_pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    data = request.get_json()
    if not data or 'results' not in data:
        return jsonify({"error": "Dados não fornecidos."}), 400

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    body_style = ParagraphStyle('body', parent=styles['Normal'], fontSize=9, leading=13)
    story = []

    story.append(Paragraph("Relatório de Validação BIM", styles['Title']))
    story.append(Spacer(1, 0.4*cm))

    SEV_COLORS = {'CRITICO': colors.HexColor('#dc2626'), 'AVISO': colors.HexColor('#ea580c'), 'INFO': colors.HexColor('#2563eb')}

    for item in data['results']:
        t = item.get('type', '')
        if t == 'RESUMO':
            c = item.get('counts', {})
            text = (f"<b>Resumo:</b> {item.get('total', 0)} problema(s) — "
                    f"🔴 {c.get('CRITICO', 0)} Crítico(s)  "
                    f"🟠 {c.get('AVISO', 0)} Aviso(s)  "
                    f"🔵 {c.get('INFO', 0)} Info")
            story.append(Paragraph(text, body_style))
            story.append(Spacer(1, 0.3*cm))
        elif t == 'SUCESSO':
            story.append(Paragraph("✓ O modelo está em conformidade.", body_style))
        elif t == 'CONFLITO':
            sev = item.get('severity', 'CRITICO')
            sev_color = SEV_COLORS.get(sev, colors.red)
            rows = [
                [Paragraph(f'<b>{sev}</b>', body_style), Paragraph(item.get('element', ''), body_style)],
                [Paragraph('<b>Mensagem</b>', body_style), Paragraph(item.get('message', ''), body_style)],
            ]
            if item.get('suggestion_llm'):
                rows.append([Paragraph('<b>Sugestão IA</b>', body_style), Paragraph(item.get('suggestion_llm', ''), body_style)])
            table = Table(rows, colWidths=[3*cm, 13*cm])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (0, 0), sev_color),
                ('TEXTCOLOR', (0, 0), (0, 0), colors.white),
                ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#f3f4f6')),
                ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#d1d5db')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
            ]))
            story.append(table)
            story.append(Spacer(1, 0.25*cm))

    doc.build(story)
    buffer.seek(0)
    return Response(
        buffer.getvalue(),
        mimetype='application/pdf',
        headers={'Content-Disposition': 'attachment; filename=relatorio_validacao.pdf'},
    )
