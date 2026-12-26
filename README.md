# Antigravity DeepSeek Desktop

Standalone Google Antigravity-style desktop client powered by **DeepSeek API (V3 / Reasoner)**, **Ollama (Local)**, **Google Gemini**, **OpenAI**, **Anthropic Claude**, **OpenRouter**, and any **OpenAI-Compatible** API.

## Build Windows `.exe`
- **GitHub Actions**: Push to `main` and download `Antigravity-Windows-EXE` (`Antigravity.exe`) from **Actions → Build Windows EXE**.
- **Local Windows**:
  ```bat
  pip install -r requirements.txt pyinstaller
  python -m antigravity_app.icon_gen
  pyinstaller --clean --noconfirm antigravity.spec
  ```
