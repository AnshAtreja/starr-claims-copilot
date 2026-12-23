import { Button } from "@/components/ui/Button";

interface Props {
  files: File[];
  onChange: (files: File[]) => void;
}

const KINDS = "application/pdf,image/jpeg,image/png";

/** Files can be dropped or chosen, in several goes. Their order is the order of the pages. */
export function FilePicker({ files, onChange }: Props) {
  return (
    <div className="grid gap-2">
      <label className="relative grid place-items-center rounded-control border-2 border-dashed border-edge px-4 py-8 text-center hover:bg-shade has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink">
        <span className="font-medium">Drop the claim&apos;s papers here, or choose files</span>
        <span className="text-small text-soft">
          PDF, JPEG or PNG: bills, summaries, cards, reports
        </span>
        {/* The input fills the label unseen: the browser itself takes files dropped on it. */}
        <input
          type="file"
          multiple
          accept={KINDS}
          className="absolute inset-0 cursor-pointer opacity-0"
          onChange={(event) => {
            onChange([...files, ...(event.target.files ?? [])]);
            event.target.value = ""; // so a file can be chosen again after removing it
          }}
        />
      </label>
      <ol className="divide-y divide-rule">
        {files.map((file, index) => (
          <li key={`${file.name}-${index}`} className="flex items-baseline gap-4 py-1.5">
            <span className="grow break-all">{file.name}</span>
            <span className="money text-soft">{kilobytes(file)}</span>
            <Button
              look="quiet"
              aria-label={`Remove ${file.name}`}
              onClick={() => onChange(files.filter((_, i) => i !== index))}
            >
              Remove
            </Button>
          </li>
        ))}
      </ol>
    </div>
  );
}

function kilobytes({ size }: File): string {
  return `${Math.max(1, Math.round(size / 1024)).toLocaleString("en-IN")} KB`;
}
