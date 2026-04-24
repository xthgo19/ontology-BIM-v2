from pathlib import Path

import ifcopenshell
import requests
from flask import current_app
from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace
from rdflib.namespace import SH

IFC_NS = Namespace("http://exemplo.org/ifc/")
PROP_NS = Namespace("http://exemplo.org/ifc/property#")

_SEVERITY_ORDER = {"CRITICO": 0, "AVISO": 1, "INFO": 2}


def _detect_severity(message):
    for prefix in _SEVERITY_ORDER:
        if message.startswith(prefix + ":"):
            return prefix, message[len(prefix) + 1:].strip()
    return "CRITICO", message


def _populate_rdf_graph_for_validation(ifc_file_path):
    model = ifcopenshell.open(ifc_file_path)
    products = model.by_type("IfcProduct")
    rdf_graph = Graph()
    rdf_graph.bind("ifc", IFC_NS)
    rdf_graph.bind("prop", PROP_NS)

    for element in products:
        if not element.GlobalId:
            continue
        uri = IFC_NS[element.GlobalId]
        rdf_graph.add((uri, RDF.type, IFC_NS[element.is_a()]))
        if element.Name:
            rdf_graph.add((uri, IFC_NS["name"], Literal(element.Name)))

        if hasattr(element, 'ContainedInStructure') and element.ContainedInStructure:
            for rel in element.ContainedInStructure:
                if hasattr(rel, 'RelatingStructure') and rel.RelatingStructure:
                    container = rel.RelatingStructure
                    rdf_graph.add((uri, PROP_NS["ContainedInStructure"], IFC_NS[container.GlobalId]))

        if hasattr(element, 'FillsVoids'):
            for rel in element.FillsVoids:
                if hasattr(rel, 'RelatingOpeningElement'):
                    opening = rel.RelatingOpeningElement
                    rdf_graph.add((uri, PROP_NS["FillsVoids"], IFC_NS[opening.GlobalId]))
    return rdf_graph


def _get_llm_suggestion(conflict_description):
    prompt = (
        f"Você é um especialista em BIM. Forneça uma sugestão de correção clara e concisa "
        f"(menos de 2 linhas) para o seguinte conflito: {conflict_description}"
    )
    try:
        payload = {
            "model": "gemma3:4b",
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        response = requests.post(current_app.config['OLLAMA_API_URL'], json=payload, timeout=60)
        response.raise_for_status()
        return response.json().get("message", {}).get("content", "Nenhuma sugestão disponível.").strip()
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Erro ao comunicar com o LLM: {e}")
        return "Não foi possível obter uma sugestão da IA."


def extract_3d_elements(ifc_file_path):
    model = ifcopenshell.open(ifc_file_path)
    entities = []
    for entity_type in ['IfcWall', 'IfcDoor', 'IfcSlab', 'IfcColumn']:
        for element in model.by_type(entity_type):
            pos = [0.0, 0.0, 0.0]
            try:
                pl = element.ObjectPlacement
                if pl and hasattr(pl, 'RelativePlacement') and pl.RelativePlacement:
                    loc = pl.RelativePlacement.Location
                    if loc and hasattr(loc, 'Coordinates'):
                        c = loc.Coordinates
                        pos = [
                            float(c[0]) if len(c) > 0 else 0.0,
                            float(c[1]) if len(c) > 1 else 0.0,
                            float(c[2]) if len(c) > 2 else 0.0,
                        ]
            except Exception:
                pass
            entities.append({
                'id': element.GlobalId,
                'type': entity_type,
                'name': element.Name or entity_type,
                'x': pos[0],
                'y': pos[1],
                'z': pos[2],
            })
    return entities


def validate_model(ifc_file_path):
    current_app.logger.info("A iniciar validação...")
    data_graph = _populate_rdf_graph_for_validation(ifc_file_path)

    shacl_rules_path_str = current_app.config['SHACL_RULES_PATH']
    shacl_rules_uri = Path(shacl_rules_path_str).as_uri()
    current_app.logger.info(f"A carregar regras SHACL de: {shacl_rules_uri}")

    shacl_graph = Graph().parse(shacl_rules_uri, format="turtle")

    conforms, results_graph, results_text = validate(
        data_graph,
        shacl_graph=shacl_graph,
        inference='rdfs',
        ont_graph=None,
        advanced=True,
        debug=False,
        meta_shacl=False,
        abort_on_first=False,
    )

    print(f"Conformidade: {results_text}")

    if conforms:
        return [{"type": "SUCESSO", "message": "O modelo está em conformidade."}]

    conflicts = []
    for s in results_graph.subjects(SH.resultSeverity, SH.Violation):
        raw_message = str(results_graph.value(s, SH.resultMessage) or "Mensagem não definida.")
        focus_node = str(results_graph.value(s, SH.focusNode) or "N/A").replace(str(IFC_NS), "ifc:")
        severity, clean_message = _detect_severity(raw_message)
        conflicts.append({
            "type": "CONFLITO",
            "severity": severity,
            "element": focus_node,
            "message": clean_message,
        })

    conflicts.sort(key=lambda x: _SEVERITY_ORDER.get(x["severity"], 99))

    for item in conflicts:
        if item["severity"] == "CRITICO":
            item["suggestion_llm"] = _get_llm_suggestion(item["message"])
        else:
            item["suggestion_llm"] = None

    counts = {"CRITICO": 0, "AVISO": 0, "INFO": 0}
    for item in conflicts:
        counts[item["severity"]] += 1

    resumo = {"type": "RESUMO", "counts": counts, "total": len(conflicts)}
    return [resumo] + conflicts
