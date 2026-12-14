import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Renders assistant Markdown. Raw HTML is not rendered (react-markdown default), so model
 * output cannot inject markup or scripts. Links open in a new tab without referrer. */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="prose-chat">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ node: _node, ...props }) => (
            <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
