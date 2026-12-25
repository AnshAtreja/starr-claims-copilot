import { type SubmitEvent, useState } from "react";
import { Field } from "@/components/Field";
import { Notice } from "@/components/Notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useSignIn } from "../api/session";
import { PasswordInput } from "./PasswordInput";

export function SignInForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [isShown, setShown] = useState(false);
  const signIn = useSignIn();

  function submit(event: SubmitEvent) {
    event.preventDefault();
    setShown(false); // nobody types any more, and browsers offer to save only a hidden password
    signIn.mutate({ username, password });
  }

  return (
    <form onSubmit={submit} className="mx-auto grid w-full max-w-sm gap-5">
      <div>
        <h1 className="text-3xl font-semibold">Sign in</h1>
        <p className="text-muted-foreground">Review claims and decide them.</p>
      </div>
      {signIn.isError && <Notice tone="problem">{signIn.error.message}</Notice>}
      <Field label="Username">
        {(control) => (
          <Input
            {...control}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            className="h-11"
          />
        )}
      </Field>
      <Field label="Password">
        {(control) => (
          <PasswordInput
            {...control}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            isShown={isShown}
            onShow={setShown}
            autoComplete="current-password"
            required
            className="h-11"
          />
        )}
      </Field>
      <Button type="submit" busy={signIn.isPending} className="h-11">
        Sign in
      </Button>
    </form>
  );
}
