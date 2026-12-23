import type { SubmitEvent } from "react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { useSignIn } from "../api/session";
import { SampleBill } from "./SampleBill";

export function SignInPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const signIn = useSignIn();

  function submit(event: SubmitEvent) {
    event.preventDefault();
    signIn.mutate({ username, password });
  }

  return (
    <main className="grid min-h-dvh items-center gap-16 p-4 sm:p-12 lg:grid-cols-[26rem_minmax(0,48rem)] lg:justify-center lg:pt-12 lg:pr-0 lg:pb-0">
      <title>Sign in, Starr Health claims</title>
      <form
        onSubmit={submit}
        className="grid w-full max-w-md gap-5 rounded-paper bg-sheet p-8 shadow-lg shadow-ink/10 lg:mb-12"
      >
        <div>
          <h1 className="text-title font-semibold font-stretch-semi-expanded">
            Starr Health claims
          </h1>
          <p className="text-soft">Sign in to review and decide claims.</p>
        </div>
        {signIn.isError && <Notice tone="problem">{signIn.error.message}</Notice>}
        <Field label="Username">
          {(control) => (
            <input
              {...control}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              required
            />
          )}
        </Field>
        <Field label="Password">
          {(control) => (
            <input
              {...control}
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          )}
        </Field>
        <Button type="submit" look="primary" busy={signIn.isPending}>
          Sign in
        </Button>
      </form>
      <SampleBill />
    </main>
  );
}
