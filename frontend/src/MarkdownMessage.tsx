import { isValidElement, useState } from 'react';
import type { ComponentProps, ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import type { Components } from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import 'highlight.js/styles/github-dark.css';

function textContent(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textContent).join('');
  if (isValidElement<{ children?: ReactNode }>(node)) return textContent(node.props.children);
  return '';
}

function codeLanguage(node: ReactNode): string {
  if (Array.isArray(node)) return node.map(codeLanguage).find(Boolean) ?? '';
  if (!isValidElement<{ className?: string; children?: ReactNode }>(node)) return '';
  return node.props.className?.match(/language-([\w+#.-]+)/)?.[1] ?? codeLanguage(node.props.children);
}

function MarkdownCodeBlock({ children }: ComponentProps<'pre'> & { node?: unknown }) {
  const [copyStatus, setCopyStatus] = useState('');
  const source = textContent(children).replace(/\n$/, '');
  const language = codeLanguage(children);

  const copyCode = async () => {
    try {
      if (!navigator.clipboard) throw new Error('Clipboard access is unavailable in this browser.');
      await navigator.clipboard.writeText(source);
      setCopyStatus('Copied');
    } catch (error) {
      setCopyStatus(error instanceof Error ? `Copy failed: ${error.message}` : 'Copy failed.');
    }
  };

  return (
    <div className="markdown-code-block">
      <div className="markdown-code-toolbar">
        <span>{language || 'CODE'}</span>
        <button type="button" aria-label="Copy code" onClick={() => void copyCode()}>
          {copyStatus || 'Copy'}
        </button>
      </div>
      <pre>{children}</pre>
      {copyStatus.startsWith('Copy failed:') && <span className="markdown-copy-status" role="status">{copyStatus}</span>}
    </div>
  );
}

const markdownComponents: Components = {
  pre: MarkdownCodeBlock
};

interface Props {
  content: string;
}

export default function MarkdownMessage({ content }: Props) {
  return (
    <div className="markdown-content">
      <ReactMarkdown rehypePlugins={[rehypeHighlight]} components={markdownComponents}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
