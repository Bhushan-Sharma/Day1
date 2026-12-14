import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, problemMessage, type Message } from "../../api/client";

export const keys = {
  conversations: ["conversations"] as const,
  messages: (id: string) => ["messages", id] as const,
};

export function useConversations() {
  return useQuery({
    queryKey: keys.conversations,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/conversations", {
        params: { query: { limit: 50 } },
      });
      if (!data) throw new Error(problemMessage(error));
      return data.items;
    },
  });
}

export function useMessages(conversationId: string | undefined) {
  return useQuery({
    queryKey: keys.messages(conversationId ?? "none"),
    enabled: Boolean(conversationId),
    queryFn: async (): Promise<Message[]> => {
      const { data, error, response } = await api.GET(
        "/api/v1/conversations/{conversation_id}/messages",
        { params: { path: { conversation_id: conversationId! } } },
      );
      if (response.status === 404) throw new NotFound();
      if (!data) throw new Error(problemMessage(error));
      return data;
    },
    retry: (count, err) => !(err instanceof NotFound) && count < 1,
  });
}

export class NotFound extends Error {}

export function useCreateConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/conversations", { body: {} });
      if (!data) throw new Error(problemMessage(error));
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.conversations }),
  });
}

export function useRenameConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, title }: { id: string; title: string }) => {
      const { data, error } = await api.PATCH("/api/v1/conversations/{conversation_id}", {
        params: { path: { conversation_id: id } },
        body: { title },
      });
      if (!data) throw new Error(problemMessage(error));
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.conversations }),
  });
}

export function useDeleteConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/v1/conversations/{conversation_id}", {
        params: { path: { conversation_id: id } },
      });
      if (!response.ok) throw new Error(problemMessage(error));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.conversations }),
  });
}
