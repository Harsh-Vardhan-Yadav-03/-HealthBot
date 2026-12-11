import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  timeout: 120000,
});

const sessionConfig = (accessToken) => ({
  headers: { Authorization: `Bearer ${accessToken}` },
});

export const startSession = (topic) =>
  api.post("/api/session/start", { topic }).then((response) => response.data);

export const searchSession = (sessionId, accessToken) =>
  api.post(`/api/session/${sessionId}/search`, null, sessionConfig(accessToken))
    .then((response) => response.data);

export const summarizeSession = (sessionId, accessToken) =>
  api.post(`/api/session/${sessionId}/summary`, null, sessionConfig(accessToken))
    .then((response) => response.data);

export const generateQuiz = (sessionId, accessToken) =>
  api.post(`/api/session/${sessionId}/quiz`, null, sessionConfig(accessToken))
    .then((response) => response.data);

export const evaluateAnswer = (sessionId, answer, accessToken) =>
  api.post(
    `/api/session/${sessionId}/evaluate`,
    { answer },
    sessionConfig(accessToken),
  ).then((response) => response.data);

export const restartSession = (sessionId, topic, accessToken) =>
  api.post(
    `/api/session/${sessionId}/restart`,
    { topic },
    sessionConfig(accessToken),
  ).then((response) => response.data);

export const endSession = (sessionId, accessToken) =>
  api.delete(`/api/session/${sessionId}`, sessionConfig(accessToken));
