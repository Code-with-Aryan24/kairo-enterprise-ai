
const BASE_URL = "http://127.0.0.1:8000";

async function request(path, options, fallback) {
  const response = await fetch(`${BASE_URL}${path}`, options);

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));

    throw new Error(
      typeof data.detail === "string" ? data.detail : fallback
    );
  }

  return response.json();
}


// System information
export function getSystemInfo() {
  return request(
    "/",
    {},
    "Unable to connect to KAIRO backend."
  );
}


// Upload document
export function uploadDocument(file) {
  const body = new FormData();
  body.append("file", file);

  return request(
    "/api/documents/upload",
    { method: "POST", body },
    "Failed to upload document."
  );
}


// List all documents
export function getDocuments() {
  return request(
    "/api/documents",
    {},
    "Failed to load documents."
  );
}


// Get individual document details
export function getDocument(id) {
  return request(
    `/api/documents/${encodeURIComponent(id)}`,
    {},
    "Failed to load document details."
  );
}


// Delete document
export function deleteDocument(id) {
  return request(
    `/api/documents/${encodeURIComponent(id)}`,
    { method: "DELETE" },
    "Failed to delete document."
  );
}


// Chat with KAIRO - Sprint 6.6.2
export function chatWithKairo(
  query,
  topK = 3,
  documentId = null,
  sessionId = null,
  executionMode = "multi_agent"
) {
  const payload = {
    query,
    top_k: topK,
    execution_mode: executionMode,
  };

  if (documentId !== null) {
    payload.document_id = documentId;
  }

  if (sessionId !== null) {
    payload.session_id = sessionId;
  }

  return request(
    "/api/chat",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
    "Failed to get a response from KAIRO."
  );
}


// Create chat session
export function createChatSession(documentId = null) {
  return request(
    "/api/chat/sessions",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        document_id: documentId,
      }),
    },
    "Failed to create a chat session."
  );
}


// List chat sessions
export function getChatSessions() {
  return request(
    "/api/chat/sessions",
    {},
    "Failed to load chat history."
  );
}


// Restore chat session
export function getChatSession(sessionId) {
  return request(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}`,
    {},
    "Failed to restore the conversation."
  );
}


// Delete chat session
export function deleteChatSession(sessionId) {
  return request(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}`,
    {
      method: "DELETE",
    },
    "Failed to delete the conversation."
  );
}


// AI Execution Analytics - Sprint 5.4
export function getAnalyticsSummary() {
  return request(
    "/api/analytics/summary",
    {},
    "Failed to load AI execution analytics."
  );
}


// Update document department classification - Sprint 6.6.1
export function updateDocumentDomains(id, domains) {
  return request(
    `/api/documents/${encodeURIComponent(id)}/domains`,
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ domains }),
    },
    "Failed to update document departments."
  );
}


// AI-assisted document classification - Sprint 7.6.1
export function classifyDocument(id) {
  return request(
    `/api/documents/${encodeURIComponent(id)}/classify`,
    {
      method: "POST",
    },
    "Failed to generate department suggestions."
  );
}
