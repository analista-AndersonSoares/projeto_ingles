# 🎙️ Speaking Coach

Aplicativo local leve em **Python + Streamlit** focado exclusivamente em destravar a **fala** e a **audição** em inglês usando **chunks reais**, processamento de áudio multimodal via **Gemini (`gemini-2.5-flash`)** e síntese de voz natural gratuita com **`edge-tts`** — **sem explicações gramaticais**.

---

## 📁 Estrutura do Projeto

```text
speaking_coach/
├── app.py                  # Interface principal Streamlit (3 módulos)
├── requirements.txt        # Dependências fixadas
├── .env.example            # Modelo para GEMINI_API_KEY
├── README.md               # Instruções de instalação e uso
├── data/                   # Criado automaticamente (SQLite + cache de áudios)
└── src/
    ├── __init__.py
    ├── database.py         # Schema SQLite, repetição espaçada e métricas
    ├── tts_engine.py       # Síntese de voz segura com edge-tts no Windows/Streamlit
    ├── llm_coach.py        # Prompts e saídas estruturadas (Pydantic) via google-genai
    └── seed_data.py        # 20 chunks práticos iniciais (cotidiano + trabalho)
```

---

## 🚀 Instalação e Execução no Windows

### 1. Pré-requisitos
- **Python 3.11 ou superior** instalado no Windows.
- Uma chave gratuita da API do Gemini: acesse [Google AI Studio](https://aistudio.google.com/apikey) e crie sua `GEMINI_API_KEY`.

### 2. Criar e ativar o ambiente virtual
Abra o **Prompt de Comando (CMD)** ou **PowerShell** dentro da pasta `speaking_coach`:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Instalar as dependências
```powershell
pip install -r requirements.txt
```

### 4. Configurar a chave da API
Copie o arquivo `.env.example` para `.env`:

```powershell
copy .env.example .env
```

Abra o arquivo `.env` e cole sua chave:

```env
GEMINI_API_KEY=sua_chave_aqui
```

### 5. Executar o aplicativo
```powershell
streamlit run app.py
```

O navegador abrirá automaticamente em `http://localhost:8501`.

---

## 🎯 Como usar os 3 Módulos

1. **Aquecimento & Shadowing:** Ouça os chunks do dia em velocidade normal (`1.0x`) ou lenta (`0.8x`), grave sua repetição e receba dicas fonéticas simples sem jargão gramatical. Avalie como **Fácil**, **Médio** ou **Travou** para agendar a revisão automática (`1`, `3`, `7` ou `15` dias).
2. **Roleplay por Voz:** Converse por voz em cenários reais com o **Modo Só Áudio** ativado por padrão para treinar a audição. Ao encerrar, receba até 3 sugestões no formato *"Você disse: X" -> "Um nativo diria: Y"* e salve direto no seu banco.
3. **Banco de Chunks & Captura Rápida:** Digite ou fale em português o que você queria saber dizer em inglês e receba uma opção casual e uma profissional prontas para ouvir e salvar.
