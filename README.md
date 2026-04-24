# Assistente e Validador BIM com IA

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.0.3-000000?logo=flask)](https://flask.palletsprojects.com)
[![SHACL](https://img.shields.io/badge/SHACL-pyshacl%200.30-6B21A8)](https://www.w3.org/TR/shacl/)
[![Three.js](https://img.shields.io/badge/Three.js-r128-black?logo=three.js)](https://threejs.org)
[![Tailwind](https://img.shields.io/badge/Tailwind-CSS-06B6D4?logo=tailwindcss)](https://tailwindcss.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License](https://img.shields.io/badge/License-MIT-22C55E)](LICENSE)

> Projeto individual desenvolvido por **Thiago** ([@xthgo19](https://github.com/xthgo19)) — Engenharia da Computação · UFMA, São Luís/MA.

Sistema web para **validação semântica, consulta inteligente e visualização 3D** de modelos BIM no formato IFC. Desenvolvido como projeto de estudo e pesquisa, combinando ontologias SHACL, grafos de conhecimento RDF, IA generativa local e renderização 3D no browser.

---

## Funcionalidades

| Funcionalidade | Descrição | Status |
|---|---|---|
| Validação SHACL com Severidade | Detecta violações com nível CRÍTICO / AVISO / INFO, ordena e agrupa | ✅ |
| Sugestões de IA | LLM local (Gemma3) gera correções para conflitos críticos | ✅ |
| Painel de Resumo | Contadores por nível de severidade no topo do relatório | ✅ |
| Exportação PDF | Relatório formatado com tabelas coloridas por severidade (ReportLab) | ✅ |
| Exportação CSV | Relatório em planilha para análise externa | ✅ |
| Visualizador 3D | Renderização de IfcWall / IfcDoor / IfcSlab / IfcColumn com Three.js | ✅ |
| Grafo de Conhecimento | Navegação visual de relações RDF com vis.js | ✅ |
| Chatbot BIM | Consultas em linguagem natural ao modelo carregado | ✅ |
| Construtor de Consultas | Interface visual para gerar perguntas SPARQL | ✅ |
| Triple Store Fuseki | Persistência e consulta semântica via SPARQL | ✅ |

---

## Stack Técnica

| Camada | Tecnologias |
|---|---|
| **Backend** | Python 3.10+, Flask 3.0.3 |
| **Processamento IFC** | ifcopenshell 0.8.2 |
| **Validação Semântica** | pyshacl 0.30.1, rdflib 7.1.1 |
| **NLP** | spaCy 3.7.5 (modelo treinado local) |
| **Triple Store** | Apache Jena Fuseki (Docker) |
| **IA Generativa** | Ollama + Gemma3:4b (Docker, local) |
| **Exportação** | ReportLab 4.2.5 (PDF), csv stdlib (CSV) |
| **Frontend** | Tailwind CSS, vis.js, Three.js r128 |

---

## Arquitetura

```
┌──────────────────────────────────────────────────────────┐
│                     Browser (SPA)                        │
│   Tailwind CSS  ·  vis.js (Grafo)  ·  Three.js (3D)     │
└────────────────────────┬─────────────────────────────────┘
                         │ HTTP / JSON
┌────────────────────────▼─────────────────────────────────┐
│                   Flask Application                      │
│                                                          │
│  routes.py                                               │
│  ├─ POST /validate       → validation_engine + model3d   │
│  ├─ POST /ask            → chatbot_logic (NLU + SPARQL)  │
│  ├─ GET  /api/full-graph → chatbot_logic                 │
│  ├─ POST /api/export/csv → csv stdlib                    │
│  └─ POST /api/export/pdf → reportlab                     │
│                                                          │
│  services/                                               │
│  ├─ validation_engine.py  (SHACL · severidade · LLM)     │
│  ├─ fuseki_manager.py     (IFC → RDF · Fuseki upload)    │
│  └─ chatbot_logic.py      (NLU · SPARQL · grafo)         │
└──────────┬──────────────────────────┬────────────────────┘
           │ SPARQL / HTTP            │ REST API
┌──────────▼──────────┐   ┌──────────▼──────────────────┐
│  Apache Jena Fuseki │   │  Ollama  (Gemma3:4b)        │
│  Triple Store RDF   │   │  Inferência LLM local       │
│  :3030              │   │  :11434                     │
└─────────────────────┘   └─────────────────────────────┘
```

---

## Fluxo de Dados

```
Usuário faz upload de .ifc
         │
         ▼
/validate (Flask)
  ├─ validation_engine.validate_model()
  │   ├─ IFC → RDF graph (ifcopenshell)
  │   ├─ Carrega regras SHACL (ifc-ontology.ttl)
  │   ├─ pyshacl.validate() com inferência RDFS
  │   ├─ Detecta severidade (CRITICO/AVISO/INFO) pelo prefixo
  │   ├─ Ordena: CRITICO primeiro
  │   ├─ Chama LLM (Ollama) apenas para CRITICO
  │   └─ Retorna [RESUMO, ...conflitos]
  │
  ├─ validation_engine.extract_3d_elements()
  │   └─ Extrai posições IfcLocalPlacement → JSON
  │
  └─ fuseki_manager.convert_ifc_to_rdf() + upload_to_fuseki()
      └─ Persiste modelo semântico no Fuseki

Browser renderiza:
  ├─ Cards coloridos por severidade + painel RESUMO
  ├─ Botões ⬇ CSV / ⬇ PDF
  ├─ Aba Grafo (vis.js, expansão por clique duplo)
  └─ Aba Visualizador 3D (Three.js, órbita + seleção)
```

---

## Estrutura do Projeto

```
ontology-BIM-v2/
├── app/
│   ├── __init__.py               # Inicialização Flask + logging
│   ├── routes.py                 # Endpoints HTTP + export CSV/PDF
│   ├── templates/
│   │   └── index.html            # Interface SPA (Grafo + 3D + Chat)
│   └── services/
│       ├── validation_engine.py  # SHACL · severidade · LLM · 3D extract
│       ├── fuseki_manager.py     # IFC → RDF · Fuseki upload · SPARQL
│       └── chatbot_logic.py      # NLU spaCy · grafo bidirecional
├── data/
│   └── ifc-ontology.ttl          # Regras SHACL com prefixos de severidade
├── nlu_model/                    # Modelo spaCy treinado (pt)
├── uploads/                      # Armazenamento temporário de .ifc
├── config.py                     # Configuração centralizada
├── docker-compose.yml            # Fuseki + Ollama
├── requirements.txt              # Dependências Python
└── run.py                        # Ponto de entrada (porta 5001)
```

---

## Setup

### Pré-requisitos

- Python 3.10+
- Docker + Docker Compose
- Git

### 1. Clonar o repositório

```bash
git clone <url-do-repositorio>
cd ontology-BIM-v2
```

### 2. Subir serviços Docker

```bash
docker compose up -d
```

Serviços iniciados:
- **Fuseki** → `http://localhost:3030` (admin / admin123)
- **Ollama** → `http://localhost:11434`

### 3. Baixar modelo LLM (primeira vez)

```bash
docker exec -it $(docker ps -qf "name=ollama") ollama pull gemma3:4b
```

### 4. Criar ambiente virtual e instalar dependências

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

### 5. Baixar modelo spaCy

```bash
python -m spacy download pt_core_news_sm
```

### 6. Criar dataset no Fuseki (primeira vez)

Acesse `http://localhost:3030`, faça login com `admin / admin123` e crie um dataset **Persistent** chamado `BIM_Knowledge_Base`.

### 7. Iniciar a aplicação

```bash
python run.py
```

Acesse `http://localhost:5001` no browser.

---

## Variáveis de Ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `SECRET_KEY` | chave interna | Segredo de sessão Flask |
| `FUSEKI_USER` | `admin` | Usuário Fuseki |
| `FUSEKI_PASSWORD` | `admin123` | Senha Fuseki |
| `FUSEKI_QUERY_ENDPOINT` | `http://localhost:3030/BIM_Knowledge_Base/query` | Endpoint SPARQL |
| `FUSEKI_GSP_ENDPOINT` | `http://localhost:3030/BIM_Knowledge_Base/data` | Graph Store Protocol |
| `OLLAMA_API_URL` | `http://localhost:11434/api/chat` | API Ollama |

---

## Regras SHACL e Severidades

As regras em `data/ifc-ontology.ttl` usam prefixos de severidade nas mensagens:

| Prefixo | Cor | Comportamento |
|---|---|---|
| `CRITICO:` | Vermelho | Bloqueia conformidade, consulta LLM para sugestão |
| `AVISO:` | Laranja | Inconsistência a revisar, sem consulta LLM |
| `INFO:` | Azul | Sugestão de boas práticas |

Regras implementadas:

| Regra | Alvo | Severidade |
|---|---|---|
| WallContainmentRule | IfcWall deve ter exatamente 1 ContainedInStructure | CRITICO |
| DoorInstallationRule | IfcDoor deve ter FillsVoids apontando para IfcWall | AVISO |
| SlabContainmentRule | IfcSlab deve estar contida em IfcBuilding | AVISO |
| ValidRelationRule | RelatingSpace deve ser IfcSpace | INFO |

---

## Autor

Este é um projeto individual. Todo o código foi escrito por:

| | |
|---|---|
| **Nome** | Thiago |
| **GitHub** | [@xthgo19](https://github.com/xthgo19) |
| **Curso** | Engenharia da Computação |
| **Instituição** | Universidade Federal do Maranhão (UFMA) |
| **Campus** | São Luís, Maranhão |
