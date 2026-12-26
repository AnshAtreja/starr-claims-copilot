import { FileTextIcon, UploadIcon, XIcon } from "lucide-react";
import { useId } from "react";
import { IconButton } from "@/components/IconButton";
import { FieldError } from "@/components/FieldError";

interface Props {
  files: File[];
  onChange: (files: File[]) => void;
  error?: string | undefined;
}

const KINDS = "application/pdf,image/jpeg,image/png";

/** Files can be dropped or chosen, in several goes. Their order is the order of the pages. */
export function FilePicker({ files, onChange, error }: Props) {
  const id = useId();
  return (
    <div className="grid gap-2">
      <label className="relative grid justify-items-center gap-1 rounded-lg border-2 border-dashed border-input px-4 py-8 text-center hover:bg-muted has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
        <UploadIcon aria-hidden className="mb-1 size-6 text-blue" />
        <span className="font-medium">Drop the claim&apos;s papers here, or choose files</span>
        <span className="text-muted-foreground">
          PDF, JPEG or PNG: bills, summaries, cards, reports
        </span>
        {/* The input fills the label unseen: the browser itself takes files dropped on it. */}
        <input
          type="file"
          multiple
          accept={KINDS}
          aria-invalid={Boolean(error)}
          aria-describedby={error && id}
          className="absolute inset-0 cursor-pointer opacity-0"
          onChange={(event) => {
            onChange([...files, ...(event.target.files ?? [])]);
            event.target.value = ""; // so a file can be chosen again after removing it
          }}
        />
      </label>
      <FieldError id={id}>{error}</FieldError>
      <ol className="divide-y">
        {files.map((file, index) => (
          <li key={`${file.name}-${index}`} className="flex items-center gap-3 py-1">
            <FileTextIcon aria-hidden className="size-4 text-teal" />
            <span className="grow break-all">{file.name}</span>
            <span className="money text-muted-foreground">{kilobytes(file)}</span>
            <IconButton
              label={`Remove ${file.name}`}
              onClick={() => onChange(files.filter((_, i) => i !== index))}
            >
              <XIcon />
            </IconButton>
          </li>
        ))}
      </ol>
    </div>
  );
}

function kilobytes({ size }: File): string {
  return `${Math.max(1, Math.round(size / 1024)).toLocaleString("en-IN")} KB`;
}
