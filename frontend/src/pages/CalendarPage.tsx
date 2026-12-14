import React from 'react';
import { Link } from 'react-router-dom';
import { Bot } from 'lucide-react';
import { CalendarPanel } from '../components/CalendarPanel';
import { useConversation } from '../context/ConversationContext';

export const CalendarPage: React.FC = () => {
  const { selectedDate } = useConversation();

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Clinic & Appointment Calendar</h1>
          <p className="text-sm text-slate-500">
            View monthly, weekly, and daily availability calculated live from doctor schedules and clinic hours
          </p>
        </div>

        <Link
          to="/assistant"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 shadow-xs"
        >
          <Bot className="w-4 h-4" />
          <span>
            {selectedDate
              ? `Ask AI Assistant about ${selectedDate}`
              : 'Open AI Booking Assistant'}
          </span>
        </Link>
      </div>

      <CalendarPanel />
    </div>
  );
};

