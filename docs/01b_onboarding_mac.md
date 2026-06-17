# 01b · Mac 入职指引（ARM / Intel 通用）

| 项目 | 值 |
|---|---|
| 适用读者 | macOS 开发者（默认 ARM M 系列芯片） |
| 读完你能做到 | 本地启动专家工作站、跑一次最小流水线 |
| 最后验证 | 2026-04-19（Shane, MacBook Pro M5） |

---

## 0. 前置

```bash
brew --version            # 没装的话: /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
python3 --version         # ≥ 3.12；没有就 brew install python@3.12
git --version
```

---

## 1. 装 uv

```bash
brew install uv           # 推荐
# 或 pip install uv
uv --version
```

---

## 2. 装系统依赖（SQL Server ODBC）

```bash
brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release
HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18 unixodbc
```

验证：

```bash
odbcinst -j        # 看到 unixODBC 信息
odbcinst -q -d     # 看到 [ODBC Driver 18 for SQL Server]
```

> ⚠️ **ARM Mac 不要装 paddlepaddle / paddleocr**：M 系列芯片没有官方 wheel，源码编译大概率失败。Stage 0 的 OCR 降级在 Mac 本地用不了，扫描版 PDF 请丢去服务器跑（生产环境有 OCR）。文本版 PDF 在 Mac 本地完全够用。

---

## 3. 拉代码 + 同步依赖

```bash
mkdir -p ~/26er && cd ~/26er
# git clone 或本地复制 GdParse/
cd GdParse
uv sync                   # 不带 --extra，OCR 跳过
```

> 第一次装 torch + sentence-transformers + FlagEmbedding 大约 ~3GB。

验证 AI 栈装好：

```bash
uv run python -c "import torch, sentence_transformers, FlagEmbedding; print('ok')"
# 输出 ok 即成功
```

---

## 4. 拿 `.env`

```bash
# 向 Shane 索取，与 zadig_agent 项目同一份 API key
cp <Shane 给的 .env> src/.env
```

必填：`GDPARSE_DB_PASSWORD`、`DEEPSEEK_API_KEY`、`BAICHUAN_API_KEY`。详见 `src/.env.template`。

---

## 5. HuggingFace 镜像

直接写到 `src/.env`：

```bash
echo 'HF_ENDPOINT=https://hf-mirror.com' >> src/.env
```

或当前 shell 临时：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

---

## 6. 预热模型（可选，提前下完省得首次启动等）

```bash
uv run python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-zh')"
uv run python -c "from FlagEmbedding import FlagReranker; FlagReranker('BAAI/bge-reranker-v2-m3')"
```

模型最终落点：`~/.cache/huggingface/hub/models--BAAI--bge-small-zh/` 和 `models--BAAI--bge-reranker-v2-m3/`。

---

## 7. 启动 + 登录

```bash
uv run uvicorn api.main:app --reload --port 8889 --app-dir src
```

浏览器：http://localhost:8889/  · 账号 `admin` / `admin123`。

---

## 8. 验证 SQL Server 连通

```bash
# 用 unixODBC 自带 isql（msodbcsql18 装好后系统就有）
isql -v "DRIVER={ODBC Driver 18 for SQL Server};SERVER=192.168.31.142,1433;DATABASE=GdParse;UID=machendong;PWD=<你的密码>;TrustServerCertificate=yes"
# 出现 SQL> 提示符 = 通了；输入 quit 退出
```

---

## 9. 常见问题

| 报错 | 解法 |
|---|---|
| `Symbol not found: ___emutls_get_address` | brew 的 unixODBC 与系统 libodbc 冲突；`brew unlink unixodbc && brew link unixodbc --force` |
| `paddlepaddle` 装不上 | 不该装。检查是不是误用了 `--extra ocr` |
| 模型 `OSError: We couldn't connect to 'https://huggingface.co'` | `HF_ENDPOINT` 没生效，重新设 + 重启 shell |
| `pyodbc.InterfaceError: Driver not found` | `GDPARSE_DB_DRIVER` 写错，应是 `ODBC Driver 18 for SQL Server`（注意空格） |
| 端口 8889 被占 | `lsof -i :8889`，杀进程或换端口 |

---

## 10. 下一步

读 `03_ai_pipeline_explained.md` 理解流水线；读 `02_architecture_tour.md` 理解代码骨架。
