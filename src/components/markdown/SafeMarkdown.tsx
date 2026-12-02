import ReactMarkdown from "react-markdown";
import rehypeRaw from "rehype-raw";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";

const challengeSchema = {
  ...defaultSchema,
  tagNames: defaultSchema.tagNames?.filter((tag) => tag !== "img"),
};

export default function SafeMarkdown({
  source,
  className,
}: {
  source: string;
  className: string;
}) {
  return (
    <div className={className}>
      <ReactMarkdown rehypePlugins={[rehypeRaw, [rehypeSanitize, challengeSchema]]}>
        {source}
      </ReactMarkdown>
    </div>
  );
}
