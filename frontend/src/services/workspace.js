
import {
  getSystemInfo,
  getDocuments,
  getChatSessions,
} from "./api";

export async function getWorkspaceOverview() {
  const [systemResult, documentsResult, sessionsResult] =
    await Promise.allSettled([
      getSystemInfo(),
      getDocuments(),
      getChatSessions(),
    ]);

  const systemAvailable =
    systemResult.status === "fulfilled";

  const documentsAvailable =
    documentsResult.status === "fulfilled";

  const sessionsAvailable =
    sessionsResult.status === "fulfilled";

  const documents = documentsAvailable
    ? documentsResult.value.documents || []
    : [];

  const sessions = sessionsAvailable
    ? sessionsResult.value.sessions || []
    : [];

  const indexedDocuments = documents.filter(
    (document) => document.indexed === true
  );

  const totalDocuments = documents.length;
  const totalIndexed = indexedDocuments.length;

  const totalChunks = indexedDocuments.reduce(
    (sum, document) =>
      sum + (Number(document.chunk_count) || 0),
    0
  );

  const totalStorageBytes = documents.reduce(
    (sum, document) =>
      sum + (Number(document.size_bytes) || 0),
    0
  );

  const totalMessages = sessions.reduce(
    (sum, session) =>
      sum + (Number(session.message_count) || 0),
    0
  );

  const indexingCoverage =
    totalDocuments > 0
      ? (totalIndexed / totalDocuments) * 100
      : 0;

  return {
    system: systemAvailable
      ? systemResult.value
      : null,

    availability: {
      system: systemAvailable,
      documents: documentsAvailable,
      sessions: sessionsAvailable,
    },

    metrics: {
      totalDocuments,
      totalIndexed,
      totalUnindexed: totalDocuments - totalIndexed,
      totalChunks,
      totalStorageBytes,
      indexingCoverage,
      totalConversations: sessions.length,
      totalMessages,
    },

    documents,
    indexedDocuments,

    recentSessions: [...sessions]
      .sort(
        (a, b) =>
          new Date(b.updated_at) -
          new Date(a.updated_at)
      )
      .slice(0, 5),

    fetchedAt: new Date().toISOString(),
  };
}
