import React from 'react';
import { MessageSquare, Trash2, Plus } from 'lucide-react';
import { ChatPanel } from '../components/ChatPanel';
import { useConversation } from '../context/ConversationContext';

export const AssistantPage: React.FC = () => {
  const {
    conversations,
    activeConversationId,
    selectConversation,
    startNewConversation,
    deleteConversation,
  } = useConversation();

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Conversation History Sidebar */}
      <div className="lg:col-span-3 bg-white rounded-2xl border border-slate-200 shadow-sm p-4 flex flex-col gap-3 max-h-[calc(100vh-9.5rem)]">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
          <button
            onClick={startNewConversation}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
          >
            <Plus className="w-3.5 h-3.5" />
            New
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-500 text-center py-6">
              No saved conversations yet. Start chatting!
            </p>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === activeConversationId;
              return (
                <div
                  key={conv.id}
                  className={`group flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border text-xs cursor-pointer transition-colors ${
                    isActive
                      ? 'bg-blue-50 border-blue-200 text-blue-900 font-medium'
                      : 'bg-white border-slate-100 text-slate-700 hover:bg-slate-50'
                  }`}
                  onClick={() => selectConversation(conv.id)}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <MessageSquare className="w-3.5 h-3.5 shrink-0 text-blue-500" />
                    <span className="truncate">{conv.title}</span>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteConversation(conv.id);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-red-100 text-slate-400 hover:text-red-600 transition-opacity"
                    title="Delete conversation"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Main Conversational Interface */}
      <div className="lg:col-span-9">
        <ChatPanel />
      </div>
    </div>
  );
};

