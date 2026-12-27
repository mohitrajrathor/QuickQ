# Chatbot Configuration

Every QuickQ chatbot has its own settings. You can edit them from the chatbot's **Settings** tab, or through the API with `PUT /api/v1/chatbots/{chatbot_id}`.

## Settings reference

| Setting | Description | Default |
| --- | --- | --- |
| `name` | Display name shown in the dashboard and the chat header. 1 to 100 characters. | required |
| `instructions` | The system prompt that sets persona, tone and scope. | "You are a helpful AI assistant." |
| `welcome_message` | The first message visitors see when they open the chat page. | empty |
| `access_type` | `public` or `restricted`. | `public` |
| `allowed_emails` | List of email addresses allowed to use a restricted chatbot. | empty list |
| `is_active` | Inactive chatbots reject all chat requests. | `true` |

## Writing good instructions

Instructions are added to the system prompt for every answer. QuickQ always appends its own grounding rules after your instructions: the model must answer only from the retrieved context, cite sources with bracketed numbers, and say that it does not know when the documents do not contain the answer. Because of these rules, your instructions do not need to repeat "only use the documents". Focus on:

- **Persona and audience**: "You are the onboarding assistant for new employees at Acme."
- **Tone and length**: "Answer in two or three short sentences unless the user asks for detail."
- **Scope**: "Only discuss Acme's HR policies. Politely decline unrelated requests."

Instructions cannot override the guardrails. Toxic output is still blocked and prompt-injection attempts in user messages are still screened.

## Access control: public vs restricted

- **Public** chatbots can be used by anyone who has the chat link `/chat/{chatbot_id}` or the chatbot's ID. This is the right choice for a website support bot.
- **Restricted** chatbots require the visitor to be signed in to QuickQ. The web chat endpoint checks the bearer token and then checks that the user's email address is in `allowed_emails`. A missing or invalid token returns HTTP 401; a valid user whose email is not on the list receives HTTP 403 with the message "Access denied: your email is not authorized for this chatbot".

API-key access works for both public and restricted chatbots because the API key itself proves the caller was authorized by the chatbot owner.

## Deactivating and deleting

Setting `is_active` to `false` pauses a chatbot: the chat page and API respond with HTTP 404 "Chatbot not found or inactive", but the chatbot stays in your dashboard and its documents are kept, so you can reactivate it at any time. Platform administrators can also deactivate any chatbot from the admin panel, for example in response to abuse.

Deleting a chatbot permanently removes the chatbot together with its documents and all of their indexed chunks.

## Limits per chatbot

A platform administrator controls the maximum number of documents per chatbot with the `max_documents_per_chatbot` platform setting. Answering behaviour such as the number of retrieved passages (`top_k`), hybrid search and reranking is configured platform-wide by the administrator rather than per chatbot.
