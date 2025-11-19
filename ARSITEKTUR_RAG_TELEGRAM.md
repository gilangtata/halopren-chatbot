# Arsitektur Teknis RAG dengan Telegram Bot

## Overview

Dokumen ini menjelaskan cara kerja teknis sistem RAG (Retrieval-Augmented Generation) yang terintegrasi dengan Telegram bot dalam project ini.

## Arsitektur Sistem

### Flow Komunikasi

```
User → Telegram → Webhook → Backend API → RAG Pipeline → LLM → Response
```

### Diagram Komponen

```
┌─────────────┐
│   Telegram  │
│     User    │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────────────────────┐
│                    Telegram Bot API                      │
└──────────────────────────┬──────────────────────────────┘
                           │ Webhook
                           ▼
┌─────────────────────────────────────────────────────────┐
│              Backend API (FastAPI)                       │
│  ┌────────────────────────────────────────────────┐    │
│  │  Webhook Endpoint                               │    │
│  │  /api/v1/webhooks/telegram/{project_id}        │    │
│  └────────────────┬───────────────────────────────┘    │
│                   ▼                                      │
│  ┌────────────────────────────────────────────────┐    │
│  │  Platform Adapter (TelegramAdapter)            │    │
│  │  - Parse message                                │    │
│  │  - Normalize format                             │    │
│  └────────────────┬───────────────────────────────┘    │
│                   ▼                                      │
│  ┌────────────────────────────────────────────────┐    │
│  │  Message Handler                                │    │
│  │  - Route messages                               │    │
│  │  - Manage context                               │    │
│  └────────────────┬───────────────────────────────┘    │
│                   ▼                                      │
│  ┌────────────────────────────────────────────────┐    │
│  │  Conversation Service                           │    │
│  │  - Load/create conversation                     │    │
│  │  - Save message history                         │    │
│  └────────────────┬───────────────────────────────┘    │
└───────────────────┼──────────────────────────────────────┘
                    ▼
┌─────────────────────────────────────────────────────────┐
│                   RAG Pipeline                           │
│  ┌────────────────────────────────────────────────┐    │
│  │  1. Retrieval                                   │    │
│  │     - Convert query to embedding                │    │
│  │     - Similarity search in vector DB            │    │
│  │     - Retrieve top-k relevant documents         │    │
│  └────────────────┬───────────────────────────────┘    │
│                   ▼                                      │
│  ┌────────────────────────────────────────────────┐    │
│  │  2. Augmentation                                │    │
│  │     - Combine retrieved context                 │    │
│  │     - Add conversation history                  │    │
│  │     - Build prompt                              │    │
│  └────────────────┬───────────────────────────────┘    │
│                   ▼                                      │
│  ┌────────────────────────────────────────────────┐    │
│  │  3. Generation                                  │    │
│  │     - Send to LLM (OpenAI/Gemini/Anthropic)    │    │
│  │     - Generate response                         │    │
│  │     - Format output                             │    │
│  └────────────────┬───────────────────────────────┘    │
└───────────────────┼──────────────────────────────────────┘
                    ▼
┌─────────────────────────────────────────────────────────┐
│              Response to User                            │
│  - Format for Telegram                                   │
│  - Send via Telegram Bot API                             │
│  - Update conversation history                           │
└─────────────────────────────────────────────────────────┘
```

## Komponen Detail

### 1. Telegram Bot (Frontend)

**File**: `examples/telegram-bot/bot.py`

Bot Telegram berfungsi sebagai interface user. Komponen ini:
- Menerima pesan dari user melalui Telegram API
- Menggunakan webhook untuk komunikasi real-time dengan backend
- Mengirim response kembali ke user

**Setup Webhook**:
```python
import requests

TELEGRAM_BOT_TOKEN = "your_bot_token"
WEBHOOK_URL = "https://your-domain.com/api/v1/webhooks/telegram/{project_id}"

# Set webhook
requests.post(
    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setWebhook",
    json={"url": WEBHOOK_URL}
)
```

### 2. Webhook Endpoint

**File**: `backend/app/api/v1/webhooks.py`

Endpoint yang menerima update dari Telegram:

```python
@router.post("/telegram/{project_id}")
async def telegram_webhook(
    project_id: str,
    request: Request,
    api_key: str = Depends(verify_api_key)
):
    # 1. Validasi API key
    # 2. Verifikasi signature Telegram
    # 3. Parse message payload
    # 4. Route ke message handler
    pass
```

**Security Features**:
- API key authentication
- Telegram signature verification
- Rate limiting per project
- Request validation

### 3. Platform Adapter

**File**: `backend/app/services/platforms/telegram_adapter.py`

Adapter yang menangani format pesan spesifik Telegram:

```python
class TelegramAdapter(BasePlatformAdapter):
    def parse_message(self, payload: dict) -> MessageContext:
        """
        Normalisasi pesan Telegram ke format internal
        """
        message = payload.get("message", {})
        
        return MessageContext(
            platform="telegram",
            user_id=str(message["from"]["id"]),
            chat_id=str(message["chat"]["id"]),
            message_text=message.get("text", ""),
            metadata={
                "username": message["from"].get("username"),
                "first_name": message["from"].get("first_name"),
                "message_id": message["message_id"]
            }
        )
    
    async def send_message(self, chat_id: str, text: str):
        """
        Kirim response ke Telegram
        """
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        await self.http_client.post(url, json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown"
        })
```

**Fitur**:
- Parse berbagai tipe pesan (text, photo, document)
- Normalisasi format ke MessageContext
- Handle Telegram-specific features (inline keyboard, etc.)
- Format response dengan Markdown/HTML

### 4. Message Handler

**File**: `backend/app/services/platforms/message_handler.py`

Orchestrator yang mengelola alur pesan:

```python
class MessageHandler:
    async def handle_message(
        self,
        project_id: str,
        message_context: MessageContext
    ) -> str:
        # 1. Load/create conversation
        conversation = await self.conversation_service.get_or_create(
            project_id=project_id,
            user_id=message_context.user_id,
            platform=message_context.platform
        )
        
        # 2. Save user message
        await self.conversation_service.add_message(
            conversation_id=conversation.id,
            role="user",
            content=message_context.message_text
        )
        
        # 3. Get RAG response
        response = await self.generation_service.generate(
            project_id=project_id,
            query=message_context.message_text,
            conversation_id=conversation.id
        )
        
        # 4. Save assistant message
        await self.conversation_service.add_message(
            conversation_id=conversation.id,
            role="assistant",
            content=response
        )
        
        return response
```

### 5. RAG Pipeline

#### A. Retrieval Phase

**File**: `backend/app/services/retrieval_service.py`

```python
async def retrieve_relevant_documents(
    self,
    project_id: str,
    query: str,
    top_k: int = 5
) -> List[Document]:
    # 1. Convert query to embedding
    query_embedding = await self.embedding_service.embed(query)
    
    # 2. Similarity search in vector database
    results = await self.vector_db.search(
        embedding=query_embedding,
        filter={"project_id": project_id},
        top_k=top_k
    )
    
    # 3. Return relevant documents
    return [
        Document(
            content=result.content,
            metadata=result.metadata,
            score=result.score
        )
        for result in results
    ]
```

**Vector Database Support**:
- Pinecone
- Qdrant
- Weaviate
- ChromaDB

#### B. Augmentation Phase

**File**: `backend/app/services/generation_service.py`

```python
async def build_prompt(
    self,
    query: str,
    documents: List[Document],
    conversation_history: List[Message]
) -> str:
    # 1. Format retrieved documents
    context = "\n\n".join([
        f"Dokumen {i+1}:\n{doc.content}"
        for i, doc in enumerate(documents)
    ])
    
    # 2. Format conversation history
    history = "\n".join([
        f"{msg.role}: {msg.content}"
        for msg in conversation_history[-5:]  # Last 5 messages
    ])
    
    # 3. Build final prompt
    prompt = f"""
Kamu adalah asisten AI yang membantu menjawab pertanyaan berdasarkan dokumen yang diberikan.

Context dari dokumen:
{context}

Riwayat percakapan:
{history}

Pertanyaan user: {query}

Jawab pertanyaan berdasarkan context di atas. Jika informasi tidak ada dalam context, katakan bahwa kamu tidak memiliki informasi tersebut.
"""
    
    return prompt
```

#### C. Generation Phase

**File**: `backend/app/services/llm/openai_service.py`

```python
async def generate(
    self,
    prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 1000
) -> str:
    response = await self.client.chat.completions.create(
        model=self.model_name,
        messages=[
            {"role": "system", "content": "Kamu adalah asisten yang membantu."},
            {"role": "user", "content": prompt}
        ],
        temperature=temperature,
        max_tokens=max_tokens
    )
    
    return response.choices[0].message.content
```

**LLM Provider Support**:
- OpenAI (GPT-3.5, GPT-4)
- Google Gemini
- Anthropic Claude

### 6. Agent System (Optional)

**File**: `backend/app/services/agents/orchestrator.py`

Sistem agent untuk routing query yang lebih kompleks:

```python
class AgentOrchestrator:
    async def process_query(
        self,
        query: str,
        context: dict
    ) -> str:
        # 1. Frontliner Agent: Klasifikasi intent
        intent = await self.frontliner_agent.classify(query)
        
        # 2. Route berdasarkan intent
        if intent.complexity == "simple":
            return await self.simple_rag_pipeline(query, context)
        elif intent.complexity == "complex":
            return await self.expert_agent.handle(query, context)
        else:
            return await self.fallback_response(query)
```

**Agent Types**:
- **Frontliner Agent**: Klasifikasi dan routing
- **Expert Agent**: Handle query kompleks
- **Specialist Agents**: Domain-specific handling

### 7. Conversation Management

**File**: `backend/app/services/conversation_service.py`

Mengelola context dan history percakapan:

```python
class ConversationService:
    async def get_or_create(
        self,
        project_id: str,
        user_id: str,
        platform: str
    ) -> Conversation:
        # Cari conversation yang ada
        conversation = await self.repository.find_by_user(
            project_id=project_id,
            user_id=user_id,
            platform=platform
        )
        
        if not conversation:
            # Buat conversation baru
            conversation = await self.repository.create(
                project_id=project_id,
                user_id=user_id,
                platform=platform
            )
        
        return conversation
    
    async def get_history(
        self,
        conversation_id: str,
        limit: int = 10
    ) -> List[Message]:
        return await self.repository.get_messages(
            conversation_id=conversation_id,
            limit=limit
        )
```

**Features**:
- Per-user conversation tracking
- Message history storage
- Context window management
- Session TTL

## Database Schema

### Conversations Table

```sql
CREATE TABLE conversations (
    id UUID PRIMARY KEY,
    project_id UUID NOT NULL,
    user_id VARCHAR(255) NOT NULL,
    platform VARCHAR(50) NOT NULL,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    
    FOREIGN KEY (project_id) REFERENCES projects(id),
    UNIQUE(project_id, user_id, platform)
);
```

### Messages Table

```sql
CREATE TABLE messages (
    id UUID PRIMARY KEY,
    conversation_id UUID NOT NULL,
    role VARCHAR(20) NOT NULL,  -- 'user' or 'assistant'
    content TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);
```

### Documents Table

```sql
CREATE TABLE documents (
    id UUID PRIMARY KEY,
    project_id UUID NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB,
    embedding_vector VECTOR(1536),  -- Untuk vector search
    created_at TIMESTAMP DEFAULT NOW(),
    
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

## Configuration

### Environment Variables

```bash
# Telegram Bot
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_WEBHOOK_URL=https://your-domain.com/api/v1/webhooks/telegram/{project_id}

# LLM Provider
LLM_PROVIDER=openai  # openai, gemini, anthropic
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4

# Vector Database
VECTOR_DB_PROVIDER=pinecone  # pinecone, qdrant, weaviate
PINECONE_API_KEY=your_pinecone_api_key
PINECONE_ENVIRONMENT=us-west1-gcp

# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/ragfactory

# Security
API_KEY_HEADER=X-API-Key
RATE_LIMIT_PER_MINUTE=60
```

### Project Configuration

```python
# backend/app/core/config.py
class Settings(BaseSettings):
    # Telegram
    telegram_bot_token: str
    telegram_webhook_url: str
    
    # LLM
    llm_provider: str = "openai"
    openai_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    
    # Vector DB
    vector_db_provider: str = "pinecone"
    pinecone_api_key: Optional[str] = None
    
    # RAG Settings
    retrieval_top_k: int = 5
    max_conversation_history: int = 10
    
    class Config:
        env_file = ".env"
```

## Alur Kerja End-to-End

### Contoh Skenario: User Bertanya tentang Produk

**1. User mengirim pesan**
```
User: "Berapa harga paket premium?"
```

**2. Telegram mengirim webhook**
```json
{
  "update_id": 123456789,
  "message": {
    "message_id": 1,
    "from": {
      "id": 987654321,
      "first_name": "John",
      "username": "john_doe"
    },
    "chat": {
      "id": 987654321,
      "type": "private"
    },
    "text": "Berapa harga paket premium?"
  }
}
```

**3. Backend menerima dan memproses**
```python
# Webhook endpoint
payload = await request.json()

# Parse dengan TelegramAdapter
message_context = telegram_adapter.parse_message(payload)
# MessageContext(
#     platform="telegram",
#     user_id="987654321",
#     chat_id="987654321",
#     message_text="Berapa harga paket premium?"
# )

# Handle message
response = await message_handler.handle_message(
    project_id="project-123",
    message_context=message_context
)
```

**4. RAG Pipeline**
```python
# Retrieval: Cari dokumen relevan
documents = await retrieval_service.retrieve(
    project_id="project-123",
    query="Berapa harga paket premium?",
    top_k=5
)
# Returns: [
#   Document(content="Paket Premium: Rp 500.000/bulan...", score=0.92),
#   Document(content="Fitur paket premium meliputi...", score=0.85),
#   ...
# ]

# Augmentation: Build prompt
prompt = await generation_service.build_prompt(
    query="Berapa harga paket premium?",
    documents=documents,
    conversation_history=[]
)

# Generation: Get LLM response
response = await llm_service.generate(prompt)
# "Paket Premium kami tersedia dengan harga Rp 500.000 per bulan..."
```

**5. Kirim response ke user**
```python
await telegram_adapter.send_message(
    chat_id="987654321",
    text=response
)
```

**6. User menerima jawaban**
```
Bot: "Paket Premium kami tersedia dengan harga Rp 500.000 per bulan. 
Paket ini mencakup fitur-fitur berikut:
- Unlimited queries
- Priority support
- Advanced analytics
- Custom integrations

Apakah ada yang ingin Anda tanyakan lebih lanjut?"
```

## Fitur Lanjutan

### 1. Rate Limiting

**File**: `backend/app/core/rate_limit.py`

```python
@router.post("/telegram/{project_id}")
@rate_limit(requests=60, window=60)  # 60 requests per minute
async def telegram_webhook(...):
    pass
```

### 2. Streaming Response

```python
async def generate_stream(prompt: str):
    async for chunk in llm_service.generate_stream(prompt):
        await telegram_adapter.send_typing_action(chat_id)
        yield chunk
```

### 3. Multi-Modal Support

```python
# Handle foto dari user
if message.get("photo"):
    photo_url = await telegram_adapter.get_file_url(
        message["photo"][-1]["file_id"]
    )
    # Process image dengan vision model
    response = await vision_service.analyze(photo_url, query)
```

### 4. Context Caching

```python
# Cache retrieved documents untuk query serupa
@cache(ttl=3600)
async def retrieve_documents(project_id: str, query: str):
    return await retrieval_service.retrieve(project_id, query)
```

### 5. Analytics & Monitoring

```python
# Track metrics
await analytics_service.track_event(
    event="message_received",
    properties={
        "project_id": project_id,
        "platform": "telegram",
        "user_id": user_id,
        "query_length": len(query),
        "response_time": response_time
    }
)
```

## Keunggulan Arsitektur

### 1. Modular & Extensible
- Platform adapter terpisah untuk setiap messaging platform
- Mudah menambah platform baru (WhatsApp, Discord, Slack)
- LLM provider abstraction untuk flexibility

### 2. Scalable
- Async processing untuk handle multiple users
- Database connection pooling
- Caching untuk optimize performance
- Horizontal scaling ready

### 3. Secure
- API key authentication per project
- Rate limiting per user dan project
- Webhook signature verification
- Input validation dan sanitization

### 4. Observable
- Comprehensive logging
- Conversation tracking
- Performance metrics
- Error monitoring

### 5. Maintainable
- Clean architecture dengan separation of concerns
- Type hints untuk better IDE support
- Comprehensive testing
- Clear documentation

## Troubleshooting

### Issue: Webhook tidak menerima update

**Solusi**:
1. Cek webhook URL sudah di-set dengan benar
2. Pastikan HTTPS enabled (Telegram requires HTTPS)
3. Verifikasi firewall tidak block incoming requests
4. Check logs untuk error messages

```bash
# Cek webhook info
curl https://api.telegram.org/bot<TOKEN>/getWebhookInfo
```

### Issue: Response lambat

**Solusi**:
1. Optimize retrieval dengan reduce top_k
2. Implement caching untuk frequent queries
3. Use faster LLM model
4. Add database indexes

### Issue: Context tidak tersimpan

**Solusi**:
1. Cek conversation_id di-pass dengan benar
2. Verify database connection
3. Check conversation TTL settings

## Best Practices

### 1. Prompt Engineering
- Gunakan clear instructions dalam system prompt
- Include examples untuk better results
- Limit context length untuk avoid token limits

### 2. Error Handling
- Implement graceful degradation
- Provide helpful error messages ke user
- Log errors untuk debugging

### 3. Performance
- Cache frequent queries
- Use connection pooling
- Implement request queuing untuk high load

### 4. Security
- Never expose API keys dalam logs
- Validate dan sanitize user input
- Implement rate limiting
- Use HTTPS untuk all communications

### 5. User Experience
- Send typing indicators saat processing
- Provide quick responses
- Handle edge cases gracefully
- Clear error messages

## Resources

### Documentation
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [OpenAI API Reference](https://platform.openai.com/docs/api-reference)

### Related Files
- `examples/telegram-bot/README.md` - Setup guide untuk Telegram bot
- `backend/PLATFORM_ADAPTERS.md` - Platform adapter documentation
- `backend/AGENT_SYSTEM.md` - Agent system documentation
- `PETUNJUK_PENGGUNAAN.md` - User guide

### Support
Untuk pertanyaan atau issue, silakan buka issue di repository atau hubungi tim development.
