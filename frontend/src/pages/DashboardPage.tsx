import React from 'react';
import { ChatPanel } from '../components/ChatPanel';
import { CalendarPanel } from '../components/CalendarPanel';
import { UpcomingAppointmentsCard } from '../components/UpcomingAppointmentsCard';

export const DashboardPage: React.FC = () => {
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      {/* Primary Focus: Conversational AI Assistant */}
      <div className="xl:col-span-7">
        <ChatPanel compact />
      </div>

      {/* Right Column: Upcoming Appointments + Interactive Calendar */}
      <div className="xl:col-span-5 space-y-5">
        <UpcomingAppointmentsCard />
        <CalendarPanel compact />
      </div>
    </div>
  );
};

