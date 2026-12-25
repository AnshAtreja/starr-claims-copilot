/** Words as they stand on a page in Hindi. */
export function InHindi({ children }: { children: string }) {
  return (
    <p lang="hi" className="text-muted-foreground">
      {children}
    </p>
  );
}
