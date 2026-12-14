/** Confirmation cards for actions the assistant proposes (bookings etc.) and their
 * outcomes. Nothing happens in the real world until the user presses Confirm here. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, problemMessage } from "../../api/client";
import { Alert, Button } from "../../components/ui";
import { keys } from "../conversations/queries";

export interface ProposalBlock {
  type: "action_proposal";
  proposal_id: string;
  tool: string;
  side_effect: "write" | "financial";
  status: string;
  summary: {
    title: string;
    details: { label: string; value: string }[];
    total: string | null;
    warnings: string[];
  };
  args_hash: string;
  expires_at: string;
  is_mock: boolean;
  outcome_message: string | null;
}

export interface ResultBlock {
  type: "action_result";
  proposal_id: string;
  status: string;
  title: string | null;
  message: string;
  reference: string | null;
  is_mock: boolean;
}

export function proposalBlocks(blocks: Record<string, unknown>[] | null | undefined) {
  return (blocks ?? []).filter((b) => b["type"] === "action_proposal") as unknown as ProposalBlock[];
}

export function resultBlock(blocks: Record<string, unknown>[] | null | undefined) {
  return (blocks ?? []).find((b) => b["type"] === "action_result") as unknown as ResultBlock | undefined;
}

const STATUS: Record<string, { label: string; tone: string }> = {
  pending: { label: "Waiting for your confirmation", tone: "bg-indigo-50 text-indigo-800" },
  executing: { label: "In progress…", tone: "bg-indigo-50 text-indigo-800" },
  succeeded: { label: "Done", tone: "bg-emerald-50 text-emerald-800" },
  failed: { label: "Didn't go through", tone: "bg-red-50 text-red-800" },
  pending_verification: { label: "Outcome unknown — check before retrying", tone: "bg-amber-50 text-amber-900" },
  cancelled: { label: "Cancelled", tone: "bg-slate-100 text-slate-600" },
  expired: { label: "Expired", tone: "bg-slate-100 text-slate-600" },
};

function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, tone: "bg-slate-100 text-slate-600" };
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${s.tone}`}>{s.label}</span>;
}

export function ProposalCard({ block, conversationId }: { block: ProposalBlock; conversationId: string }) {
  const qc = useQueryClient();
  const [agreed, setAgreed] = useState(false);
  const expired = new Date(block.expires_at).getTime() <= Date.now();
  const status = block.status === "pending" && expired ? "expired" : block.status;
  const financial = block.side_effect === "financial";

  const decide = useMutation({
    mutationFn: async (decision: "confirm" | "cancel") => {
      const params = { path: { action_id: block.proposal_id } };
      const { data, error } =
        decision === "confirm"
          ? await api.POST("/api/v1/actions/{action_id}/confirm", {
              params,
              body: { args_hash: block.args_hash, confirm_total: financial ? block.summary.total : null },
            })
          : await api.POST("/api/v1/actions/{action_id}/cancel", { params });
      if (!data) throw new Error(problemMessage(error, "Could not update this action."));
      return data;
    },
    // The server updated this card and added an outcome message: reload the conversation.
    onSettled: () => qc.invalidateQueries({ queryKey: keys.messages(conversationId) }),
  });

  const pending = status === "pending" && !decide.isSuccess;
  return (
    <section
      aria-label={block.summary.title}
      className="mb-3 rounded-xl border border-indigo-200 bg-white p-4 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="font-medium text-slate-900">{block.summary.title}</h3>
        <StatusBadge status={decide.isPending ? "executing" : status} />
      </div>
      {block.is_mock && (
        <p className="mt-2 rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">
          Test integration — nothing real will be booked or charged
        </p>
      )}
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        {block.summary.details.map((d) => (
          <div key={d.label} className="contents">
            <dt className="text-slate-500">{d.label}</dt>
            <dd className="text-slate-900">{d.value}</dd>
          </div>
        ))}
        {block.summary.total && (
          <div className="contents">
            <dt className="font-medium text-slate-700">Total</dt>
            <dd className="font-semibold text-slate-900">{block.summary.total}</dd>
          </div>
        )}
      </dl>
      {block.summary.warnings.filter((w) => !block.is_mock || !/mock/i.test(w)).map((w) => (
        <p key={w} className="mt-2 text-xs text-amber-800">{w}</p>
      ))}
      {block.outcome_message && status !== "pending" && (
        <p className="mt-2 text-sm text-slate-600">{block.outcome_message}</p>
      )}
      {decide.error && (
        <div className="mt-3">
          <Alert>{decide.error.message}</Alert>
        </div>
      )}
      {pending && (
        <div className="mt-4 space-y-3">
          {financial && (
            <label className="flex items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="mt-0.5" />
              I agree to pay {block.summary.total}
            </label>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => decide.mutate("confirm")}
              disabled={decide.isPending || (financial && !agreed)}
            >
              {decide.isPending ? "Confirming…" : "Confirm"}
            </Button>
            <Button variant="ghost" onClick={() => decide.mutate("cancel")} disabled={decide.isPending}>
              Cancel
            </Button>
          </div>
          <p className="text-xs text-slate-400">
            Nothing happens until you confirm. Expires {new Date(block.expires_at).toLocaleTimeString([], { timeStyle: "short" })}.
          </p>
        </div>
      )}
    </section>
  );
}

export function ActionResultCard({ block }: { block: ResultBlock }) {
  return (
    <section aria-label={`Result: ${block.title ?? "action"}`} className="rounded-xl border border-slate-200 bg-white p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium text-slate-900">{block.title}</span>
        <StatusBadge status={block.status} />
      </div>
      <p className="mt-1 text-slate-700">{block.message}</p>
      {block.reference && (
        <p className="mt-1 text-slate-600">
          Reference: <code className="rounded bg-slate-100 px-1">{block.reference}</code>
        </p>
      )}
      {block.is_mock && <p className="mt-1 text-xs text-amber-800">Test integration — nothing real happened.</p>}
    </section>
  );
}
