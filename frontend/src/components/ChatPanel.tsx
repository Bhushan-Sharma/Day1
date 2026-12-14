import React, { useEffect, useRef, useState } from 'react';
import {
  Mic,
  MicOff,
  Send,
  Volume2,
  VolumeX,
  Plus,
  Loader2,
  Sparkles,
  Calendar,
  X,
  AlertCircle,
  Bot,
  User as UserIcon,
} from 'lucide-react';
import { useConversation } from '../context/ConversationContext';
import { voiceService } from '../voice/voiceService';
import type { VoiceState } from '../types';

const QUICK_PROMPTS = [
  'I want to book an appointment with a dentist tomorrow.',
  'What clinics are available in Chandigarh?',
  'Show my upcoming appointments.',
];

const VOICE_STATE_BADGES: Record<
  VoiceState,
  { label: string; classes: string; dot: string }
> = {
  idle: {
    label: 'Idle',
    classes: 'bg-slate-100 text-slate-600 border-slate-200',
    dot: 'bg-slate-400',
  },
  listening: {
    label: 'Listening...',
    classes: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    dot: 'bg-emerald-500 animate-ping',
  },
  processing: {
    label: 'Processing...',
    classes: 'bg-blue-50 text-blue-700 border-blue-200',
    dot: 'bg-blue-500 animate-pulse',
  },
  speaking: {
    label: 'Speaking',
    classes: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    dot: 'bg-indigo-500 animate-pulse',
  },
  error: {
    label: 'Voice Error',
    classes: 'bg-red-50 text-red-700 border-red-200',
    dot: 'bg-red-500',
  },
};

export const ChatPanel: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const {
    messages,
    selectedDate,
    setSelectedDate,
    sending,
    loadingHistory,
    error,
    clearError,
    sendMessage,
    startNewConversation,
  } = useConversation();

  const [inputText, setInputText] = useState('');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [voiceState, setVoiceState] = useState<VoiceState>('idle');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [autoSpeak, setAutoSpeak] = useState(true);

  const recognitionRef = useRef<{ start: () => void; stop: () => void } | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const speechSupported = voiceService.isRecognitionSupported();
  const synthesisSupported = voiceService.isSynthesisSupported();

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending, interimTranscript]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      voiceService.stopSpeaking();
    };
  }, []);

  const handleSendText = async (textToSend: string, fromVoice = false) => {
    const trimmed = textToSend.trim();
    if (!trimmed || sending) return;

    if (!fromVoice) setInputText('');
    setVoiceState(fromVoice ? 'processing' : 'idle');
    setVoiceError(null);

    const reply = await sendMessage(trimmed);

    if (reply && (fromVoice || autoSpeak) && synthesisSupported) {
      setVoiceState('speaking');
      voiceService.speak(reply, {
        onStart: () => setVoiceState('speaking'),
        onEnd: () => setVoiceState('idle'),
        onError: () => setVoiceState('idle'),
      });
    } else {
      setVoiceState('idle');
    }
  };

  const handleToggleMic = () => {
    if (!speechSupported) {
      setVoiceState('error');
      setVoiceError(
        'Voice recognition is not supported in this browser. Please type your message below.'
      );
      return;
    }

    if (voiceState === 'listening') {
      recognitionRef.current?.stop();
      setVoiceState('idle');
      setInterimTranscript('');
      return;
    }

    if (voiceState === 'speaking') {
      voiceService.stopSpeaking();
    }

    setVoiceError(null);
    const controller = voiceService.createRecognition({
      onStart: () => {
        setVoiceState('listening');
        setInterimTranscript('');
      },
      onInterim: (transcript) => {
        setInterimTranscript(transcript);
      },
      onFinal: (transcript) => {
        setInterimTranscript('');
        handleSendText(transcript, true);
      },
      onError: (msg) => {
        setInterimTranscript('');
        setVoiceState('error');
        setVoiceError(msg);
      },
      onEnd: () => {
        setVoiceState((prev) => (prev === 'listening' ? 'idle' : prev));
      },
    });

    if (controller) {
      recognitionRef.current = controller;
      try {
        controller.start();
      } catch {
        setVoiceState('error');
        setVoiceError('Could not start microphone. Please try again or type your message.');
      }
    }
  };

  const handleStopSpeaking = () => {
    voiceService.stopSpeaking();
    setVoiceState('idle');
  };

  const badge = VOICE_STATE_BADGES[sending && voiceState !== 'processing' ? 'processing' : voiceState];

  return (
    <div
      className={`bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col overflow-hidden ${
        compact ? 'h-[640px]' : 'h-[calc(100vh-9.5rem)] min-h-[540px]'
      }`}
    >
      {/* Chat Header */}
      <div className="px-4 sm:px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-gradient-to-r from-blue-50/60 to-emerald-50/40">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-blue-600 text-white flex items-center justify-center shadow-sm">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-900">AI Clinic Assistant</h2>
            <p className="text-xs text-slate-500">
              Book, check slots, reschedule, or cancel via voice or text
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* Voice State Indicator */}
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${badge.classes}`}
          >
            <span className={`w-2 h-2 rounded-full ${badge.dot}`} />
            {badge.label}
          </span>

          {voiceState === 'speaking' && (
            <button
              onClick={handleStopSpeaking}
              className="px-2.5 py-1 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 transition-colors"
            >
              Stop Audio
            </button>
          )}

          <button
            onClick={() => {
              if (autoSpeak) voiceService.stopSpeaking();
              setAutoSpeak((v) => !v);
            }}
            title={autoSpeak ? 'Mute AI spoken responses' : 'Enable AI spoken responses'}
            className={`p-2 rounded-lg border text-xs transition-colors ${
              autoSpeak
                ? 'border-blue-200 bg-blue-50 text-blue-700'
                : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
            }`}
          >
            {autoSpeak ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
          </button>

          <button
            onClick={startNewConversation}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-slate-200 text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Chat</span>
          </button>
        </div>
      </div>

      {/* Selected Calendar Date Context + AI Voice Disclosure */}
      <div className="px-4 py-2 bg-slate-50/80 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
        <p className="text-slate-500 flex items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5 text-blue-500 shrink-0" />
          <span>
            Spoken responses use AI-generated voice synthesis.
            {!speechSupported && ' (Speech input unavailable in this browser — text mode active.)'}
          </span>
        </p>

        {selectedDate && (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-blue-100 text-blue-800 font-medium">
            <Calendar className="w-3 h-3" />
            <span>Calendar focus: {selectedDate}</span>
            <button
              onClick={() => setSelectedDate(null)}
              className="hover:text-blue-950"
              aria-label="Clear selected date context"
            >
              <X className="w-3 h-3" />
            </button>
          </span>
        )}
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4 bg-slate-50/40">
        {loadingHistory ? (
          <div className="h-full flex items-center justify-center text-slate-400 gap-2 text-sm">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Loading conversation...</span>
          </div>
        ) : messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto py-8">
            <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-blue-500 to-emerald-500 text-white flex items-center justify-center shadow-md mb-4">
              <Mic className="w-7 h-7" />
            </div>
            <h3 className="text-base font-semibold text-slate-900 mb-1">
              How can I help you today?
            </h3>
            <p className="text-sm text-slate-500 mb-5">
              Tap the microphone to speak naturally, or type a message to find clinics, check real-time doctor slots, and book appointments.
            </p>
            <div className="flex flex-col gap-2 w-full">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => handleSendText(prompt, false)}
                  className="text-left px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white hover:border-blue-300 hover:bg-blue-50/40 text-xs sm:text-sm text-slate-700 transition-colors"
                >
                  “{prompt}”
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={msg.id}
                className={`flex items-start gap-2.5 ${isUser ? 'flex-row-reverse' : ''}`}
              >
                <div
                  className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 ${
                    isUser
                      ? 'bg-emerald-600 text-white'
                      : 'bg-blue-100 text-blue-700'
                  }`}
                >
                  {isUser ? <UserIcon className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                </div>
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap leading-relaxed shadow-xs ${
                    isUser
                      ? 'bg-blue-600 text-white rounded-tr-sm'
                      : 'bg-white border border-slate-200 text-slate-800 rounded-tl-sm'
                  }`}
                >
                  {msg.content}
                </div>
              </div>
            );
          })
        )}

        {interimTranscript && (
          <div className="flex items-start gap-2.5 flex-row-reverse">
            <div className="w-8 h-8 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
              <Mic className="w-4 h-4 animate-pulse" />
            </div>
            <div className="max-w-[82%] rounded-2xl rounded-tr-sm px-4 py-2.5 text-sm bg-emerald-50 border border-emerald-200 text-emerald-900 italic">
              {interimTranscript}...
            </div>
          </div>
        )}

        {sending && (
          <div className="flex items-start gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-blue-100 text-blue-700 flex items-center justify-center shrink-0">
              <Bot className="w-4 h-4" />
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl rounded-tl-sm px-4 py-3 text-sm text-slate-500 flex items-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
              <span>Checking clinic records & preparing response...</span>
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Errors Banner */}
      {(error || voiceError) && (
        <div className="px-4 py-2.5 bg-red-50 border-t border-red-100 flex items-center justify-between gap-2 text-xs text-red-700">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error || voiceError}</span>
          </div>
          <button
            onClick={() => {
              clearError();
              setVoiceError(null);
              if (voiceState === 'error') setVoiceState('idle');
            }}
            className="text-red-500 hover:text-red-700 font-medium"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Input & Microphone Controls */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSendText(inputText, false);
        }}
        className="p-3 sm:p-4 border-t border-slate-200 bg-white flex items-center gap-2.5"
      >
        <button
          type="button"
          onClick={handleToggleMic}
          disabled={sending}
          title={
            !speechSupported
              ? 'Voice input not supported in this browser'
              : voiceState === 'listening'
                ? 'Stop listening'
                : 'Start voice input'
          }
          className={`relative w-11 h-11 rounded-full flex items-center justify-center shrink-0 transition-all shadow-sm ${
            voiceState === 'listening'
              ? 'bg-emerald-600 text-white ring-4 ring-emerald-200 scale-105'
              : speechSupported
                ? 'bg-gradient-to-br from-blue-600 to-emerald-500 text-white hover:opacity-95'
                : 'bg-slate-200 text-slate-400 cursor-not-allowed'
          }`}
        >
          {voiceState === 'listening' ? (
            <MicOff className="w-5 h-5" />
          ) : (
            <Mic className="w-5 h-5" />
          )}
        </button>

        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder={
            voiceState === 'listening'
              ? 'Listening... speak clearly'
              : 'Type your message (e.g., "Dentist in Chandigarh tomorrow")...'
          }
          disabled={sending}
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 text-sm text-slate-800"
        />

        <button
          type="submit"
          disabled={sending || !inputText.trim()}
          className="h-11 px-4 rounded-xl bg-blue-600 text-white font-medium text-sm hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors shrink-0"
        >
          <Send className="w-4 h-4" />
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
};

