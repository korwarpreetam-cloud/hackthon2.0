import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { ChatConversationDTO, ChatMessageDTO } from '../types';
import { UncertaintyBadge } from '../components/common/UncertaintyBadge';
import { CitationCard } from '../components/common/CitationCard';
import {
  MessageSquare,
  Plus,
  Send,
  Sparkles,
  Bot,
  User,
  Copy,
  Check,
  ThumbsUp,
  ThumbsDown,
  HelpCircle,
  Clock,
  ShieldCheck,
} from 'lucide-react';

const SUGGESTED_PROMPTS = [
  'What was decided about the budget for Project Titan?',
  'Who approved the latest infrastructure migration?',
  'Why was the launch timeline adjusted?',
  'Show any conflicting claims or disputed policies.',
];

export const ChatPage: React.FC = () => {
  const [conversations, setConversations] = useState<ChatConversationDTO[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeMessages, setActiveMessages] = useState<ChatMessageDTO[]>([]);
  const [inputContent, setInputContent] = useState('');
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [feedbackGiven, setFeedbackGiven] = useState<Record<string, string>>({});

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    loadConversations();
  }, []);

  const loadConversations = async () => {
    try {
      const convs = await api.listChatConversations();
      setConversations(convs);
      if (convs.length > 0 && !activeConvId) {
        selectConversation(convs[0].conversation_id);
      }
    } catch (_) {}
  };

  const selectConversation = async (convId: string) => {
    setActiveConvId(convId);
    try {
      const conv = await api.getChatConversation(convId);
      setActiveMessages(conv.messages || []);
    } catch (_) {}
  };

  const startNewConversation = async () => {
    try {
      const newConv = await api.createChatConversation('New Conversation');
      setConversations((prev) => [newConv, ...prev]);
      setActiveConvId(newConv.conversation_id);
      setActiveMessages([]);
    } catch (_) {}
  };

  const handleSendMessage = async (textToSend?: string) => {
    const text = textToSend || inputContent;
    if (!text.trim() || loading) return;

    let targetConvId = activeConvId;
    if (!targetConvId) {
      const newConv = await api.createChatConversation(text.slice(0, 30));
      targetConvId = newConv.conversation_id;
      setActiveConvId(targetConvId);
      setConversations((prev) => [newConv, ...prev]);
    }

    // Optimistically add user message
    const tempUserMsg: ChatMessageDTO = {
      id: `usr-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    };
    setActiveMessages((prev) => [...prev, tempUserMsg]);
    setInputContent('');
    setLoading(true);

    try {
      const assistantResp = await api.sendChatMessage(targetConvId, text);
      setActiveMessages((prev) => [...prev, assistantResp]);
      loadConversations(); // refresh title if updated
    } catch (err: any) {
      const errorMsg: ChatMessageDTO = {
        id: `err-${Date.now()}`,
        role: 'assistant',
        content: `Error: Unable to synthesize answer (${err.message}). Please verify network or access permissions.`,
        timestamp: new Date().toISOString(),
      };
      setActiveMessages((prev) => [...prev, errorMsg]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeMessages, loading]);

  const copyToClipboard = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleFeedback = (msgId: string, type: 'up' | 'down') => {
    setFeedbackGiven((prev) => ({ ...prev, [msgId]: type }));
  };

  return (
    <div className="flex h-[calc(100vh-8.5rem)] bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
      {/* Left Conversation List Sidebar */}
      <div className="w-64 border-r border-slate-200 bg-slate-50 flex flex-col shrink-0">
        <div className="p-3 border-b border-slate-200">
          <button
            onClick={startNewConversation}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-semibold shadow-sm transition-colors"
          >
            <Plus className="w-4 h-4" />
            New Conversation
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-400 p-4 text-center italic">No conversations yet.</p>
          ) : (
            conversations.map((conv) => (
              <button
                key={conv.conversation_id}
                onClick={() => selectConversation(conv.conversation_id)}
                className={`w-full text-left px-3 py-2.5 rounded-lg text-xs font-medium flex items-center gap-2 truncate transition-colors ${
                  activeConvId === conv.conversation_id
                    ? 'bg-brand-50 text-brand-700 font-semibold border border-brand-200'
                    : 'text-slate-600 hover:bg-slate-200/60'
                }`}
              >
                <MessageSquare className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                <span className="truncate flex-1">{conv.title || 'Untitled Conversation'}</span>
              </button>
            ))
          )}
        </div>
      </div>

      {/* Main Chat Interface */}
      <div className="flex-1 flex flex-col bg-slate-50/50 min-w-0">
        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {activeMessages.length === 0 ? (
            <div className="max-w-xl mx-auto py-12 text-center space-y-4">
              <div className="w-12 h-12 bg-brand-100 text-brand-600 rounded-2xl flex items-center justify-center mx-auto shadow-sm">
                <Sparkles className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">Ask Organizational AI</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  Ask natural-language questions about decisions, project ownership, timelines, and rationales. All answers are grounded in verified evidence.
                </p>
              </div>

              <div className="pt-4">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-2">
                  Suggested Questions
                </span>
                <div className="flex flex-col gap-2">
                  {SUGGESTED_PROMPTS.map((prompt, idx) => (
                    <button
                      key={idx}
                      onClick={() => handleSendMessage(prompt)}
                      className="px-4 py-2.5 bg-white hover:bg-brand-50 border border-slate-200 hover:border-brand-300 rounded-xl text-xs text-slate-700 text-left transition-all shadow-sm"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            activeMessages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 max-w-3xl ${isUser ? 'ml-auto flex-row-reverse' : 'mr-auto'}`}
                >
                  <div
                    className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 text-white text-xs shadow-sm ${
                      isUser ? 'bg-slate-800' : 'bg-brand-600'
                    }`}
                  >
                    {isUser ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                  </div>

                  <div className={`space-y-3 ${isUser ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`p-4 rounded-2xl text-xs leading-relaxed shadow-sm ${
                        isUser
                          ? 'bg-slate-900 text-white rounded-tr-none'
                          : 'bg-white text-slate-800 border border-slate-200 rounded-tl-none'
                      }`}
                    >
                      {/* Assistant Header Badge */}
                      {!isUser && msg.uncertainty_status && (
                        <div className="flex items-center justify-between gap-4 mb-2 pb-2 border-b border-slate-100">
                          <UncertaintyBadge status={msg.uncertainty_status} size="sm" />
                          <div className="flex items-center gap-1 text-[10px] text-slate-400">
                            <ShieldCheck className="w-3 h-3 text-emerald-500" />
                            Grounded Synthesis
                          </div>
                        </div>
                      )}

                      <p className="whitespace-pre-wrap">{msg.content}</p>

                      {/* Assistant Citations */}
                      {!isUser && msg.evidence_citations && msg.evidence_citations.length > 0 && (
                        <div className="mt-4 pt-3 border-t border-slate-100 space-y-2">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                            Evidence Citations ({msg.evidence_citations.length})
                          </span>
                          <div className="grid grid-cols-1 gap-2">
                            {msg.evidence_citations.map((cit, idx) => (
                              <CitationCard key={idx} citation={cit} index={idx} />
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Assistant Actions Toolbar */}
                      {!isUser && (
                        <div className="flex items-center justify-between pt-3 mt-3 border-t border-slate-100 text-[11px] text-slate-400">
                          <div className="flex items-center gap-2">
                            <button
                              onClick={() => copyToClipboard(msg.id, msg.content)}
                              className="hover:text-slate-600 p-1 rounded hover:bg-slate-100 flex items-center gap-1"
                              title="Copy answer"
                            >
                              {copiedId === msg.id ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                              <span>{copiedId === msg.id ? 'Copied' : 'Copy'}</span>
                            </button>
                            <span>•</span>
                            <div className="flex items-center gap-1">
                              <button
                                onClick={() => handleFeedback(msg.id, 'up')}
                                className={`p-1 rounded hover:bg-slate-100 ${feedbackGiven[msg.id] === 'up' ? 'text-emerald-600 font-bold' : ''}`}
                                title="Helpful"
                              >
                                <ThumbsUp className="w-3 h-3" />
                              </button>
                              <button
                                onClick={() => handleFeedback(msg.id, 'down')}
                                className={`p-1 rounded hover:bg-slate-100 ${feedbackGiven[msg.id] === 'down' ? 'text-rose-600 font-bold' : ''}`}
                                title="Inaccurate / Missing Context"
                              >
                                <ThumbsDown className="w-3 h-3" />
                              </button>
                            </div>
                          </div>
                          <span>{new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}

          {loading && (
            <div className="flex gap-3 max-w-xl mr-auto">
              <div className="w-8 h-8 rounded-full bg-brand-600 flex items-center justify-center text-white shrink-0">
                <Bot className="w-4 h-4 animate-pulse" />
              </div>
              <div className="p-4 bg-white border border-slate-200 rounded-2xl rounded-tl-none shadow-sm flex items-center gap-2 text-xs text-slate-500">
                <div className="w-2 h-2 rounded-full bg-brand-600 animate-bounce"></div>
                <div className="w-2 h-2 rounded-full bg-brand-600 animate-bounce [animation-delay:0.2s]"></div>
                <div className="w-2 h-2 rounded-full bg-brand-600 animate-bounce [animation-delay:0.4s]"></div>
                <span>Retrieving evidence and verifying citations...</span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Bottom Input Area */}
        <div className="p-4 border-t border-slate-200 bg-white">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendMessage();
            }}
            className="flex items-center gap-2 max-w-3xl mx-auto"
          >
            <input
              type="text"
              placeholder="Ask a question about organizational decisions, projects, or rationales..."
              value={inputContent}
              onChange={(e) => setInputContent(e.target.value)}
              disabled={loading}
              className="flex-1 px-4 py-3 bg-slate-50 border border-slate-300 rounded-xl text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:bg-white transition-all"
            />
            <button
              type="submit"
              disabled={loading || !inputContent.trim()}
              className="px-4 py-3 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-300 text-white rounded-xl text-xs font-semibold transition-colors flex items-center gap-1.5 shadow-sm"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Ask</span>
            </button>
          </form>
          <p className="text-[10px] text-center text-slate-400 mt-2">
            The Missing Context grounds every answer in verifiable Layer 1–6 records. Unsupported queries return explicit uncertainty statuses.
          </p>
        </div>
      </div>
    </div>
  );
};
