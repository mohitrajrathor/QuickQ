# Getting Started with QuickQ

This guide takes you from a new account to a working chatbot in five steps.

## Step 1: Create an account

Open the QuickQ web app and choose **Sign up** (the `/register` page). Enter your email address and a password of at least 8 characters. Email addresses are stored in lowercase, so `Jane@Example.com` and `jane@example.com` are the same account. Passwords are never stored in plain text; QuickQ stores only a bcrypt hash.

After registering you are signed in automatically and taken to the **Chatbots** dashboard at `/dashboard`. Later you can sign in again from the `/login` page.

If a platform administrator has turned off sign-ups (the `signups_enabled` platform setting), new registrations are rejected until sign-ups are turned back on.

## Step 2: Create a chatbot

On the dashboard, choose **New chatbot**. Give it a name (1 to 100 characters) and, optionally, instructions that describe its persona and tone, for example "You are the support assistant for Acme. Answer briefly and politely." If you leave the instructions empty, the default is "You are a helpful AI assistant." You can change everything later from the chatbot's settings.

## Step 3: Add documents

Open the chatbot and go to the **Documents** tab. Upload PDF, DOCX, TXT or Markdown (.md) files, or paste a web page URL. Each document moves through the statuses `pending`, `processing` and finally `ready`. If something goes wrong, the status becomes `failed` and the error message is shown next to the document. Processing runs in the background, so you can keep working while documents are indexed. The chatbot can only use documents whose status is `ready`.

## Step 4: Test the chatbot

Use the **Chat** or playground view to ask questions. Each answer shows the sources it used, numbered to match the inline citations [1], [2] in the answer text. You can switch between **Standard** and **Agentic** mode to compare answers; agentic mode also shows the steps it took (plan, search, reflect, answer).

## Step 5: Share or integrate

You have two ways to put the chatbot in front of users:

1. **Share the web chat link.** Every chatbot has a hosted chat page at `/chat/{chatbot_id}`. Public chatbots can be used by anyone with the link. Restricted chatbots require the visitor to sign in with an email address that is on the chatbot's allowed list.
2. **Call the REST API.** Create an API key in the chatbot's **API keys** tab and send requests to `POST /api/v1/chat/{chatbot_id}` with the key in the `X-API-Key` header. The plaintext key is shown only once, so copy it immediately.

## Optional: Evaluate quality

Before launching, upload a CSV test set in the **Evaluation** tab to measure answer quality with RAGAS metrics. See the Evaluation guide for the file format.

## Running QuickQ yourself

QuickQ can be self-hosted with Docker Compose. The compose file starts PostgreSQL 16 with pgvector, Redis, the FastAPI backend, a Celery worker and the Vue frontend. You need a Groq API key in the `GROQ_API_KEY` environment variable for the LLM. Locally, the frontend runs on port 5173 and the backend API on port 8000, with interactive API documentation (Swagger UI) at `/docs`.
