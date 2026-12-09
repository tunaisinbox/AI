# Google Colab (T4 GPU) 用 オールインワン・サーバーコード
# これ1つをColabのセルに貼って実行すれば、モデル読み込み〜API公開まで完了します。

!pip install -q -U transformers accelerate bitsandbytes requests fastapi uvicorn pyngrok nest_asyncio

from typing import List, Optional
import json
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import nest_asyncio
import uvicorn
from pyngrok import ngrok

# ==========================================
# 設定項目（必要に応じて書き換えてください）
# ==========================================
MODEL_ID = "Qwen/Qwen2.5-7B-Instruct"  # 軽量化したい場合は "Qwen/Qwen2.5-3B-Instruct" に変更可
NGROK_AUTH_TOKEN = "3C4KCwUdOKeUeLbkwZigiPnUApH_7Yf21b3E7eukJvtpdiV3F"  # ngrokのトークンを使う場合はここに貼り付け
EXPECTED_API_KEY = "aN27rceCEDMYVH8ZexCU4skxFTfmAHztHAKInil6"  # 合言葉を設定する場合はここに文字列を入れる（例: "my-secret-123"）

# ==========================================
# 1. モデル読み込み（4bit量子化）
# ==========================================
bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_quant_type="nf4",
)

print(f"モデル ({MODEL_ID}) を読み込み中...")
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    quantization_config=bnb_config,
    device_map="auto",
)
print("モデル読み込み完了！")

# ==========================================
# 2. デフォルトのキャラ設定・ロアブック
# ==========================================
DEFAULT_WORLD_PACK = {
    "character": {
        "name": "アオイ",
        "persona": "{{char}}は少しクールだが面倒見がいい幼馴染。{{user}}のことは気にかけている。語尾は「〜だね」「〜かな」。",
        "world": "放課後の静かな図書室。夕日が差し込んでいる。",
        "style_rule": "行動や表情などの情景描写は *アスタリスク* で囲み、セリフは「」で書くこと。1回の返答は120〜220文字程度でテンポよく返すこと。",
    },
    "lorebook": [
        {
            "keywords": ["屋上", "鍵", "合鍵"],
            "content": "旧校舎の屋上は普段施錠されているが、{{char}}は図書委員の先生から予備の鍵を預かっている。",
        }
    ],
}

def replace_vars(text: str, char_name: str, user_name: str) -> str:
    return text.replace("{{char}}", char_name).replace("{{user}}", user_name)

def build_system_prompt(pack: dict, mem: dict, user_input: str) -> str:
    char = pack.get("character", {})
    char_name = char.get("name", "AI")
    user_name = mem.get("user_name", "キミ")

    last_ai = ""
    for m in reversed(mem.get("messages", [])):
        if m.get("role") == "assistant":
            last_ai = m.get("content", "")
            break

    search_text = f"{user_input}\n{last_ai}"
    matched_lore = []
    for item in pack.get("lorebook", []):
        if any(kw in search_text for kw in item.get("keywords", [])):
            matched_lore.append(replace_vars(item.get("content", ""), char_name, user_name))

    lore_str = "\n".join(f"- {x}" for x in matched_lore) if matched_lore else "なし"
    mem_str = "\n".join(f"- {x}" for x in mem.get("summary_memory", [])) or "なし"

    return f"""あなたは「{char_name}」としてロールプレイを行うキャラクターAIです。
【ユーザー名】{user_name}
【性格・設定】{replace_vars(char.get('persona', ''), char_name, user_name)}
【現在の世界観・状況】{replace_vars(char.get('world', ''), char_name, user_name)}
【記憶メモ】
{mem_str}
【関連する世界観設定（ロアブック）】
{lore_str}
【出力ルール】{replace_vars(char.get('style_rule', ''), char_name, user_name)}"""

# ==========================================
# 3. FastAPI サーバー定義
# ==========================================
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class MessageItem(BaseModel):
    role: str
    content: str

class MemoryState(BaseModel):
    user_name: Optional[str] = "キミ"
    summary_memory: List[str] = []
    messages: List[MessageItem] = []

class ChatRequest(BaseModel):
    message: str
    user_name: Optional[str] = "キミ"
    world_pack: Optional[dict] = None
    memory_state: Optional[MemoryState] = None

@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_ID}

@app.post("/chat")
def chat_endpoint(req: ChatRequest, x_ai_key: Optional[str] = Header(default=None)):
    if EXPECTED_API_KEY and x_ai_key != EXPECTED_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    pack = req.world_pack if req.world_pack else DEFAULT_WORLD_PACK
    user_name = req.user_name or (req.memory_state.user_name if req.memory_state and req.memory_state.user_name else "キミ")

    history = [{"role": m.role, "content": m.content} for m in (req.memory_state.messages if req.memory_state else [])]
    summary_mem = list(req.memory_state.summary_memory) if req.memory_state else []

    if not history or history[-1]["role"] != "user" or history[-1]["content"] != req.message:
        history.append({"role": "user", "content": req.message})

    temp_mem = {
        "user_name": user_name,
        "summary_memory": summary_mem,
        "messages": history[:-1],
    }

    sys_prompt = build_system_prompt(pack, temp_mem, req.message)
    prompt_messages = [{"role": "system", "content": sys_prompt}]

    for m in history[-10:]:
        prompt_messages.append({"role": m["role"], "content": m["content"]})

    text = tokenizer.apply_chat_template(prompt_messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(model.device)

    with torch.no_grad():
        out = model.generate(
            **inputs,
            max_new_tokens=200,
            temperature=0.8,
            top_p=0.9,
            repetition_penalty=1.1,
            do_sample=True,
        )

    gen_ids = out[0][inputs["input_ids"].shape[1]:]
    reply = tokenizer.decode(gen_ids, skip_special_tokens=True).strip()

    history.append({"role": "assistant", "content": reply})

    return {
        "reply": reply,
        "memory_state": {
            "user_name": user_name,
            "summary_memory": summary_mem,
            "messages": history,
        },
    }

# ==========================================
# 4. ngrok で外部公開
# ==========================================
nest_asyncio.apply()
if NGROK_AUTH_TOKEN:
    ngrok.set_auth_token(NGROK_AUTH_TOKEN)

public_url = ngrok.connect(8000).public_url
print("==========================================")
print("公開API URL:", public_url)
print("※ Workersの環境変数 COLAB_API_URL または Webのプロフィール画面に設定してください")
print("==========================================")

uvicorn.run(app, host="0.0.0.0", port=8000)
