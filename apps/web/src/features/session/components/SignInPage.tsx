import type { SubmitEvent } from "react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/Field";
import { Notice } from "@/components/Notice";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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
    <main className="grid min-h-dvh items-center gap-16 p-4 sm:p-12 lg:grid-cols-[24rem_minmax(0,46rem)] lg:justify-center lg:pr-0 lg:pb-0">
      <title>Sign in, Starr Health claims</title>
      <div className="absolute top-4 right-4">
        <ThemeSwitch />
      </div>
      <Card className="w-full max-w-md lg:mb-12">
        <form onSubmit={submit} className="grid gap-5 px-(--card-spacing)">
          <div>
            <img src="/icon.svg" alt="" className="mb-4 size-9" />
            <h1 className="text-2xl font-semibold">Starr Health claims</h1>
            <p className="text-muted-foreground">Sign in to review and decide claims.</p>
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
                required
              />
            )}
          </Field>
          <Field label="Password">
            {(control) => (
              <Input
                {...control}
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
            )}
          </Field>
          <Button type="submit" busy={signIn.isPending}>
            Sign in
          </Button>
        </form>
      </Card>
      <SampleBill />
    </main>
  );
}
