import React, { useState, useEffect, useRef } from 'react';
import {
  Send,
  ThumbsUp,
  ThumbsDown,
  Sparkles,
  FileCheck,
  RefreshCw,
  Plus,
  Trash2,
  MessageSquare,
  AlertCircle,
  X,
  CornerDownRight,
} from 'lucide-react';
import {
  askStreamApi,
  submitFeedbackApi,
  getConversationsApi,
  createConversationApi,
  getConversationDetailApi,
  deleteConversationApi,
  AskResponse,
  TraceStep,
  ConversationSummary,
} from '../api/client';
import { CitationCard } from './CitationCard';
import { TraceTimeline } from './TraceTimeline';

interface ChatViewProps {
  token: string;
}

interface Message {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  queryText?: string;
  data?: AskResponse;
  feedbackGiven?: number;
}

export const ChatView: React.FC<ChatViewProps> = ({ token }) => {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const loadConversations = async () => {
    if (!token) return;
    setLoadingHistory(true);
    try {
      const list = await getConversationsApi(token);
      setConversations(list);
    } catch (err: any) {
      console.error('Failed to load conversations', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    setActiveConvId(null);
    setMessages([]);
    setErrorMsg(null);
    loadConversations();
  }, [token]);

  const handleNewConversation = async () => {
    if (!token) return;
    setErrorMsg(null);
    try {
      const created = await createConversationApi(token, 'New Conversation');
      setConversations((prev) => [created, ...prev]);
      setActiveConvId(created.id);
      setMessages([]);
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not create new conversation');
    }
  };

  const handleSelectConversation = async (convId: string) => {
    if (!token || loading) return;
    setErrorMsg(null);
    setLoadingHistory(true);
    try {
      const detail = await getConversationDetailApi(convId, token);
      setActiveConvId(detail.id);
      const mapped: Message[] = [];
      let lastUserText = '';
      for (const m of detail.messages) {
        if (m.sender === 'user') {
          lastUserText = m.text;
          mapped.push({ id: m.id, sender: 'user', text: m.text });
        } else {
          mapped.push({
            id: m.id,
            sender: 'agent',
            text: m.text,
            queryText: lastUserText,
            data: {
              answer: m.text,
              citations: m.citations || [],
              trace: m.trace || [],
              grounded: m.grounded,
              abstained: m.abstained,
              faithfulness: m.faithfulness,
              latency_ms: m.latency_ms,
              token_estimate: 0,
              intent: m.intent || 'factual',
              follow_up_questions: m.follow_up_questions || [],
              conversation_id: detail.id,
            },
          });
        }
      }
      setMessages(mapped);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to load conversation history');
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleDeleteConversation = async (e: React.MouseEvent, convId: string) => {
    e.stopPropagation();
    if (!token) return;
    try {
      await deleteConversationApi(convId, token);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to delete conversation');
    }
  };

  const submitQuestion = async (questionText: string) => {
    if (!questionText.trim() || loading || !token) return;

    const userText = questionText.trim();
    setQuery('');
    setErrorMsg(null);

    // Ensure an active conversation exists in DB so history & context persist
    let convId = activeConvId;
    if (!convId) {
      try {
        const created = await createConversationApi(token, userText.slice(0, 80));
        convId = created.id;
        setActiveConvId(convId);
        setConversations((prev) => [created, ...prev]);
      } catch (err: any) {
        setErrorMsg(err.message || 'Failed to initialize conversation');
        return;
      }
    }

    const userMsgId = Date.now().toString();
    const agentMsgId = (Date.now() + 1).toString();

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, sender: 'user', text: userText },
      {
        id: agentMsgId,
        sender: 'agent',
        text: '',
        queryText: userText,
        data: {
          answer: '',
          citations: [],
          trace: [],
          grounded: false,
          abstained: false,
          faithfulness: 0,
          latency_ms: 0,
          token_estimate: 0,
          intent: 'streaming',
          follow_up_questions: [],
          conversation_id: convId,
        },
      },
    ]);
    setLoading(true);

    const traceSteps: TraceStep[] = [];
    let accumulated = '';

    try {
      await askStreamApi(
        userText,
        token,
        {
          onStep: (step) => {
            traceSteps.push(step);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === agentMsgId && m.data
                  ? { ...m, data: { ...m.data, trace: [...traceSteps] } }
                  : m
              )
            );
          },
          onToken: (tok) => {
            accumulated += tok;
            setMessages((prev) =>
              prev.map((m) => (m.id === agentMsgId ? { ...m, text: accumulated } : m))
            );
          },
          onDone: (meta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === agentMsgId && m.data
                  ? {
                      ...m,
                      text: accumulated.trim() || 'I do not have sufficient information to answer this question.',
                      data: {
                        ...m.data,
                        answer: accumulated.trim(),
                        citations: meta.citations || [],
                        grounded: Boolean(meta.grounded),
                        abstained: Boolean(meta.abstained),
                        faithfulness: meta.faithfulness ?? 0,
                        latency_ms: meta.latency_ms ?? 0,
                        intent: meta.intent || 'factual',
                        follow_up_questions: meta.follow_up_questions || [],
                        trace: [...traceSteps],
                      },
                    }
                  : m
              )
            );
          },
        },
        convId
      );
      await loadConversations();
    } catch (err: any) {
      const msg = err.message || 'Failed to communicate with RAG backend';
      setErrorMsg(msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === agentMsgId
            ? { ...m, text: `Error: ${msg}`, data: undefined }
            : m
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    await submitQuestion(query);
  };

  const handleFeedback = async (msgId: string, rating: number, queryText: string, answerText: string) => {
    try {
      await submitFeedbackApi(queryText, answerText, rating, token);
      setMessages((prev) =>
        prev.map((m) => (m.id === msgId ? { ...m, feedbackGiven: rating } : m))
      );
    } catch (err: any) {
      setErrorMsg(err.message || 'Feedback submission failed');
    }
  };

  const sampleQueries = [
    'How many vacation days do full-time employees get?',
    'What is the password policy and minimum length?',
    'What are the engineering salary bands?',
    'What is the expense limit for home office equipment?',
  ];

  return (
    <div className="flex-1 flex h-full bg-slate-950 overflow-hidden">
      {/* Chat History Sidebar (desktop) */}
      <div className="hidden lg:flex w-64 border-r border-slate-800 bg-slate-900/30 flex-col flex-shrink-0">
        <div className="p-3 border-b border-slate-800">
          <button
            type="button"
            onClick={handleNewConversation}
            disabled={loading}
            className="w-full flex items-center justify-center space-x-2 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition disabled:opacity-40 shadow-sm"
          >
            <Plus className="w-4 h-4" />
            <span>New Conversation</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          <div className="px-2 py-1.5 text-[10px] font-semibold text-slate-500 uppercase tracking-wider flex items-center justify-between">
            <span>Chat History</span>
            {loadingHistory && <RefreshCw className="w-3 h-3 animate-spin text-slate-400" />}
          </div>

          {conversations.length === 0 ? (
            <div className="px-3 py-6 text-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-xl mx-1">
              No conversations yet. Ask a question to start.
            </div>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === activeConvId;
              return (
                <div
                  key={conv.id}
                  onClick={() => handleSelectConversation(conv.id)}
                  className={`group flex items-center justify-between px-2.5 py-2 rounded-lg text-xs cursor-pointer transition ${
                    isActive
                      ? 'bg-blue-600/15 text-blue-300 border border-blue-500/30'
                      : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  <div className="flex items-center space-x-2 min-w-0 flex-1">
                    <MessageSquare className="w-3.5 h-3.5 flex-shrink-0 text-slate-500" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium">{conv.title}</div>
                      <div className="text-[10px] text-slate-500 font-mono">
                        {conv.message_count} msgs
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => handleDeleteConversation(e, conv.id)}
                    aria-label="Delete conversation"
                    title="Delete conversation"
                    className="opacity-60 group-hover:opacity-100 p-1 rounded hover:bg-rose-500/20 hover:text-rose-400 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Main Conversation Area */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Active Conversation Header (desktop) */}
        <div className="hidden lg:flex items-center justify-between px-6 py-2.5 border-b border-slate-800/80 bg-slate-900/30">
          <div className="flex items-center space-x-2 min-w-0">
            <MessageSquare className="w-4 h-4 text-blue-400 flex-shrink-0" />
            <span className="text-xs font-medium text-slate-200 truncate">
              {conversations.find((c) => c.id === activeConvId)?.title || 'New Conversation'}
            </span>
          </div>
          <span className="text-[11px] font-mono text-slate-500">
            {messages.length} {messages.length === 1 ? 'message' : 'messages'}
          </span>
        </div>

        {/* Mobile conversation bar */}
        <div className="lg:hidden px-4 py-2 border-b border-slate-800 bg-slate-900/50 flex items-center gap-2">
          <select
            value={activeConvId || ''}
            onChange={(e) => {
              if (e.target.value) handleSelectConversation(e.target.value);
            }}
            className="flex-1 text-xs bg-slate-800 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="">Select conversation...</option>
            {conversations.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title} ({c.message_count})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={handleNewConversation}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium flex items-center gap-1"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New</span>
          </button>
        </div>
        {errorMsg && (
          <div className="mx-6 mt-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-rose-400 flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="p-1 rounded hover:bg-rose-500/20"
              aria-label="Dismiss error"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Messages area */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6 max-w-4xl w-full mx-auto">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-12 space-y-5">
              <div className="w-12 h-12 rounded-2xl bg-blue-600/15 border border-blue-500/30 flex items-center justify-center">
                <Sparkles className="w-6 h-6 text-blue-400" />
              </div>
              <div className="space-y-1.5 max-w-lg">
                <h3 className="text-base font-semibold text-slate-100">
                  Enterprise Knowledge Assistant
                </h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Ask questions across your uploaded PDFs, DOCX, and internal policy documents. Answers are grounded with source document names, page numbers, and multi-turn conversation context.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-2xl w-full pt-2">
                {sampleQueries.map((sq, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => submitQuestion(sq)}
                    className="text-left p-3 rounded-xl bg-slate-900/80 border border-slate-800 hover:border-blue-500/40 hover:bg-slate-900 text-xs text-slate-300 transition"
                  >
                    {sq}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${
                  m.sender === 'user' ? 'items-end' : 'items-start'
                }`}
              >
                <div
                  className={`max-w-2xl rounded-2xl px-5 py-3.5 text-sm leading-relaxed shadow-sm ${
                    m.sender === 'user'
                      ? 'bg-blue-600 text-white rounded-br-none'
                      : 'bg-slate-900 border border-slate-800 text-slate-100 rounded-bl-none'
                  }`}
                >
                  {m.text ? (
                    <p className="whitespace-pre-wrap">{m.text}</p>
                  ) : (
                    <div className="flex items-center space-x-2 text-slate-400 text-xs">
                      <RefreshCw className="w-3.5 h-3.5 text-blue-400 animate-spin" />
                      <span>Agent planning, retrieving &amp; verifying evidence...</span>
                    </div>
                  )}

                  {m.data?.cached && (
                    <div className="mt-2 text-[10px] font-mono text-emerald-400 flex items-center gap-1">
                      <Sparkles className="w-3 h-3" />
                      <span>Served from Semantic Cache (Zero Cross-Tenant Leakage)</span>
                    </div>
                  )}
                </div>

                {/* Citations, Follow-ups & Trace for agent messages */}
                {m.data && (
                  <div className="max-w-2xl w-full mt-3 space-y-3">
                    {/* Citations list */}
                    {m.data.citations && m.data.citations.length > 0 && (
                      <div className="space-y-1.5">
                        <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1">
                          <FileCheck className="w-3 h-3 text-blue-400" />
                          Grounded Citations ({m.data.citations.length})
                        </span>
                        <div className="grid grid-cols-1 gap-2">
                          {m.data.citations.map((c, i) => (
                            <CitationCard key={c.chunk_id || i} citation={c} index={i} />
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Follow-up Question Suggestions */}
                    {m.data.follow_up_questions && m.data.follow_up_questions.length > 0 && (
                      <div className="space-y-1.5">
                        <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1">
                          <CornerDownRight className="w-3 h-3 text-blue-400" />
                          Suggested Follow-ups
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {m.data.follow_up_questions.map((fq, idx) => (
                            <button
                              key={idx}
                              type="button"
                              disabled={loading}
                              onClick={() => submitQuestion(fq)}
                              className="text-left text-[11px] px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700/80 hover:border-blue-500/50 hover:text-blue-300 text-slate-300 transition disabled:opacity-40"
                            >
                              {fq}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Agent Trace */}
                    {m.data.trace && m.data.trace.length > 0 && (
                      <TraceTimeline
                        trace={m.data.trace}
                        grounded={m.data.grounded}
                        faithfulness={m.data.faithfulness}
                        abstained={m.data.abstained}
                        latencyMs={m.data.latency_ms}
                      />
                    )}

                    {/* Feedback buttons */}
                    <div className="flex items-center space-x-2 pt-1 text-xs text-slate-500">
                      <span>Helpful answer?</span>
                      <button
                        type="button"
                        aria-label="Thumbs up"
                        onClick={() => handleFeedback(m.id, 1, m.queryText || 'Unknown query', m.text)}
                        className={`p-1.5 rounded hover:bg-slate-800 transition ${
                          m.feedbackGiven === 1 ? 'text-emerald-400 bg-slate-800' : 'text-slate-400'
                        }`}
                      >
                        <ThumbsUp className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Thumbs down"
                        onClick={() => handleFeedback(m.id, -1, m.queryText || 'Unknown query', m.text)}
                        className={`p-1.5 rounded hover:bg-slate-800 transition ${
                          m.feedbackGiven === -1 ? 'text-rose-400 bg-slate-800' : 'text-slate-400'
                        }`}
                      >
                        <ThumbsDown className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input container */}
        <div className="p-4 border-t border-slate-800 bg-slate-900/40">
          <div className="max-w-4xl mx-auto">
            <form onSubmit={handleSend} className="relative flex items-center">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={
                  activeConvId
                    ? 'Ask a follow-up question or start a new topic...'
                    : 'Ask a question across internal company documents...'
                }
                disabled={loading}
                className="w-full bg-slate-900 border border-slate-800 rounded-xl pl-4 pr-12 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition disabled:opacity-60"
              />
              <button
                type="submit"
                aria-label="Send message"
                disabled={loading || !query.trim()}
                className="absolute right-2 px-3 py-1.5 rounded-lg bg-blue-600 text-white disabled:opacity-40 disabled:hover:bg-blue-600 hover:bg-blue-500 transition shadow-sm"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
