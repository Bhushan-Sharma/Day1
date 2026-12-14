import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { agentApi } from '../api/services';
import { getApiErrorMessage } from '../api/client';
import type { Conversation, ConversationMessage } from '../types';
import { useAuth } from './AuthContext';

const ACTIVE_CONVERSATION_KEY = 'clinic_ai_active_conversation';

interface ConversationContextValue {
  conversations: Conversation[];
  activeConversationId: string | null;
  messages: ConversationMessage[];
  selectedDate: string | null;
  highlightedDates: string[];
  calendarRefreshKey: number;
  sending: boolean;
  loadingHistory: boolean;
  error: string | null;
  setSelectedDate: (date: string | null) => void;
  selectConversation: (id: string) => Promise<void>;
  startNewConversation: () => void;
  deleteConversation: (id: string) => Promise<void>;
  sendMessage: (text: string) => Promise<string | null>;
  refreshConversations: () => Promise<void>;
  triggerCalendarRefresh: () => void;
  clearError: () => void;
}

const ConversationContext = createContext<ConversationContextValue | undefined>(undefined);

export const ConversationProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(() =>
    localStorage.getItem(ACTIVE_CONVERSATION_KEY)
  );
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [highlightedDates, setHighlightedDates] = useState<string[]>([]);
  const [calendarRefreshKey, setCalendarRefreshKey] = useState(0);
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const triggerCalendarRefresh = useCallback(() => {
    setCalendarRefreshKey((k) => k + 1);
  }, []);

  const refreshConversations = useCallback(async () => {
    if (!user) return;
    try {
      const list = await agentApi.listConversations();
      setConversations(list);
    } catch {
      // ignore transient list failure
    }
  }, [user]);

  const selectConversation = useCallback(async (id: string) => {
    setLoadingHistory(true);
    setError(null);
    try {
      const conv = await agentApi.getConversation(id);
      setActiveConversationId(conv.id);
      localStorage.setItem(ACTIVE_CONVERSATION_KEY, conv.id);
      setMessages(conv.messages ?? []);
    } catch {
      localStorage.removeItem(ACTIVE_CONVERSATION_KEY);
      setActiveConversationId(null);
      setMessages([]);
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    if (!user) {
      setConversations([]);
      setMessages([]);
      setActiveConversationId(null);
      return;
    }

    refreshConversations();
    const savedId = localStorage.getItem(ACTIVE_CONVERSATION_KEY);
    if (savedId) {
      selectConversation(savedId);
    }
  }, [user, refreshConversations, selectConversation]);

  const startNewConversation = () => {
    localStorage.removeItem(ACTIVE_CONVERSATION_KEY);
    setActiveConversationId(null);
    setMessages([]);
    setHighlightedDates([]);
    setError(null);
  };

  const deleteConversation = async (id: string) => {
    await agentApi.deleteConversation(id);
    if (activeConversationId === id) {
      startNewConversation();
    }
    await refreshConversations();
  };

  const sendMessage = async (text: string): Promise<string | null> => {
    const trimmed = text.trim();
    if (!trimmed) return null;

    setSending(true);
    setError(null);

    const optimisticUserMsg: ConversationMessage = {
      id: `temp-${Date.now()}`,
      conversationId: activeConversationId || 'pending',
      role: 'user',
      content: trimmed,
      createdAt: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);

    try {
      const res = await agentApi.chat({
        message: trimmed,
        conversationId: activeConversationId || undefined,
        selectedDate: selectedDate || undefined,
      });

      setActiveConversationId(res.conversationId);
      localStorage.setItem(ACTIVE_CONVERSATION_KEY, res.conversationId);

      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUserMsg.id),
        res.userMessage,
        res.assistantMessage,
      ]);

      if (res.sideEffects.highlightedDates.length > 0) {
        setHighlightedDates(res.sideEffects.highlightedDates);
        setSelectedDate(res.sideEffects.highlightedDates[0]);
      }

      if (res.sideEffects.calendarUpdated) {
        triggerCalendarRefresh();
      }

      await refreshConversations();
      return res.reply;
    } catch (err) {
      const msg = getApiErrorMessage(err);
      setError(msg);
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUserMsg.id));
      return null;
    } finally {
      setSending(false);
    }
  };

  return (
    <ConversationContext.Provider
      value={{
        conversations,
        activeConversationId,
        messages,
        selectedDate,
        highlightedDates,
        calendarRefreshKey,
        sending,
        loadingHistory,
        error,
        setSelectedDate,
        selectConversation,
        startNewConversation,
        deleteConversation,
        sendMessage,
        refreshConversations,
        triggerCalendarRefresh,
        clearError: () => setError(null),
      }}
    >
      {children}
    </ConversationContext.Provider>
  );
};

export function useConversation() {
  const ctx = useContext(ConversationContext);
  if (!ctx) throw new Error('useConversation must be used inside ConversationProvider');
  return ctx;
}

