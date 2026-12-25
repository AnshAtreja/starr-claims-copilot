import { Brand } from "@/components/Brand";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { SampleBill } from "./SampleBill";
import { SignInForm } from "./SignInForm";

/** The form alone in the middle, on a phone as on a tablet. A wide screen has room for two halves:
 * the form, and a picture of what the workbench does. */
export function SignInPage() {
  return (
    <main className="grid min-h-dvh lg:grid-cols-2">
      <title>Sign in, Starr Health claims</title>
      <div className="grid grid-rows-[1fr_auto_1fr] gap-8 p-4 sm:p-6">
        <header className="flex items-center justify-between self-start">
          <Brand />
          <ThemeSwitch />
        </header>
        <SignInForm />
      </div>
      <SampleBill />
    </main>
  );
}
