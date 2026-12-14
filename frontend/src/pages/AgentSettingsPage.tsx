import React, { useEffect, useState } from 'react';
import { Check, Loader2, RotateCcw, ShieldCheck, SlidersHorizontal } from 'lucide-react';
import { agentApi } from '../api/services';
import { getApiErrorMessage } from '../api/client';

export const AgentSettingsPage: React.FC = () => {
  const [instructions, setInstructions] = useState('');
  const [defaultInstructions, setDefaultInstructions] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    agentApi
      .getConfig()
      .then((cfg) => {
        setInstructions(cfg.customInstructions);
        setDefaultInstructions(cfg.defaultInstructions);
      })
      .catch((err) => setError(getApiErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const cfg = await agentApi.updateConfig({ customInstructions: instructions });
      setInstructions(cfg.customInstructions);
      setSavedMsg('Custom agent instructions saved.');
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const cfg = await agentApi.updateConfig({ resetToDefault: true });
      setInstructions(cfg.customInstructions);
      setSavedMsg('Instructions reset to default.');
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-lg font-bold text-slate-900 flex items-center gap-2">
          <SlidersHorizontal className="w-5 h-5 text-blue-600" />
          <span>Agent Configuration &amp; Custom Instructions</span>
        </h1>
        <p className="text-sm text-slate-500">
          Customize the AI assistant&apos;s tone, phrasing, and scheduling preferences.
        </p>
      </div>

      <div className="p-4 rounded-2xl bg-blue-50 border border-blue-200 flex items-start gap-3 text-xs text-blue-900">
        <ShieldCheck className="w-5 h-5 text-blue-600 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold">Core Safety &amp; Verification Guardrails Always Active</p>
          <p className="text-blue-800">
            The backend always enforces core clinical safety rules, explicit confirmation before booking/cancelling/rescheduling, database-verified availability, and patient authorization. Custom instructions guide tone and preferences without overriding core safeguards.
          </p>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
          {error}
        </div>
      )}
      {savedMsg && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
          <Check className="w-4 h-4" />
          <span>{savedMsg}</span>
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-2">
            Custom Agent Instructions
          </label>
          {loading ? (
            <div className="h-40 flex items-center justify-center text-sm text-slate-400">
              Loading configuration...
            </div>
          ) : (
            <textarea
              rows={6}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g., You are a friendly clinic appointment assistant. Speak politely and keep responses short. Always ask one question at a time. Prefer morning appointments when the user has no preference."
              className="w-full px-4 py-3 rounded-xl border border-slate-200 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            disabled={saving || loading}
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset to Default</span>
          </button>

          <button
            type="submit"
            disabled={saving || loading}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 disabled:opacity-50"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            <span>Save Instructions</span>
          </button>
        </div>

        {defaultInstructions && (
          <div className="pt-3 border-t border-slate-100 text-xs text-slate-500">
            <span className="font-medium text-slate-700">Default template:</span> {defaultInstructions}
          </div>
        )}
      </form>
    </div>
  );
};

