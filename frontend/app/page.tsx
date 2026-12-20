import Link from "next/link";
import { ArrowDownRight, ArrowRight, HeartHandshake, MapPin, PackageCheck, Sparkles } from "lucide-react";
import { ZariaMark } from "./components/ZariaLogo";

export default function Home() {
  return (
    <main className="auth-page overflow-hidden">
      <nav className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-4 sm:gap-4 sm:px-8 sm:py-5">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 sm:gap-3" aria-label="Zaria home">
          <span className="grid h-9 w-9 place-items-center rounded-2xl bg-[var(--lime)] text-[var(--ink)] sm:h-10 sm:w-10">
            <ZariaMark className="h-6 w-6 sm:h-7 sm:w-7" />
          </span>
          <span className="whitespace-nowrap">
            <span className="block text-sm font-extrabold leading-tight sm:text-base">Zaria</span>
            <span className="hidden text-xs text-[var(--muted)] sm:block">Neighbors helping neighbors</span>
          </span>
        </Link>
        <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
          <Link href="/login" className="auth-button-secondary min-h-10 whitespace-nowrap px-3 py-2 text-xs sm:min-h-11 sm:px-5 sm:text-sm">Sign in</Link>
          <Link href="/register" className="auth-button-primary min-h-10 whitespace-nowrap px-3 py-2 text-xs sm:min-h-11 sm:px-5 sm:text-sm">
            Create account <ArrowRight className="hidden h-4 w-4 sm:block" />
          </Link>
        </div>
      </nav>

      <section className="mx-auto grid min-h-[min(720px,calc(100vh-80px))] max-w-7xl items-center gap-5 px-4 pb-8 pt-2 sm:gap-10 sm:px-8 sm:pb-12 sm:pt-6 lg:grid-cols-[0.92fr_1.08fr] lg:gap-14 lg:pb-20">
        <div className="relative z-10 order-1 py-4 sm:py-8 lg:py-0">
          <p className="inline-flex items-center gap-2 rounded-full bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-bold text-[var(--lime)]">
            <Sparkles className="h-3.5 w-3.5" /> Warmth travels farther together
          </p>
          <h1 className="mt-4 max-w-xl text-[2.35rem] font-bold leading-[1.08] text-[var(--cream)] sm:mt-5 sm:text-5xl lg:text-6xl">
            A warmer city starts with <span className="text-[var(--lime)]">one small act.</span>
          </h1>
          <p className="mt-4 max-w-lg text-sm leading-6 text-[var(--muted)] sm:mt-5 sm:text-lg sm:leading-7">
            Give winter essentials. Help deliver them to neighbors who need warmth.
          </p>
          <div className="mt-6 grid gap-3 sm:mt-8 sm:grid-cols-2">
            <Link href="/explore" className="auth-button-primary min-h-12 px-5">
              Explore Live Relief Map <MapPin className="h-4 w-4" />
            </Link>
            <Link href="/dispatch" className="auth-button-secondary min-h-12 px-5">
              Live Dispatch Board <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="mt-8 hidden flex-wrap gap-x-6 gap-y-3 border-t border-[var(--line)] pt-5 text-sm font-semibold text-[var(--muted)] sm:flex">
            <span className="inline-flex items-center gap-2"><PackageCheck className="h-4 w-4 text-[var(--lime)]" /> Careful handoffs</span>
            <span className="inline-flex items-center gap-2"><MapPin className="h-4 w-4 text-[var(--lime)]" /> Help close to home</span>
          </div>
        </div>

        <div role="img" aria-label="A blanket parcel ready to travel to a neighbor" className="relative order-2 grid min-h-[250px] place-items-center overflow-hidden rounded-[28px] border border-[var(--line)] bg-[var(--surface)] sm:min-h-[470px] lg:min-h-[580px]">
          <div className="absolute left-[12%] top-[15%] rotate-[-12deg] text-[var(--pink)]"><Sparkles className="h-8 w-8" /></div>
          <div className="absolute right-[13%] top-[24%] rotate-12 text-[var(--sky)]"><Sparkles className="h-6 w-6" /></div>
          <div className="absolute bottom-[22%] left-[18%] rotate-[-18deg] text-[var(--yellow)]"><Sparkles className="h-5 w-5" /></div>
          <div className="relative mt-[-2rem] h-52 w-56 -translate-y-6 sm:h-64 sm:w-72 sm:translate-y-0">
            <div className="absolute bottom-0 left-1/2 h-36 w-48 -translate-x-1/2 rounded-[20px] border-2 border-[#87632a] bg-[var(--yellow)] sm:h-44 sm:w-60" />
            <div className="absolute bottom-28 left-1/2 h-10 w-52 -translate-x-1/2 -rotate-2 rounded-xl border-2 border-[#87632a] bg-[#f9d977] sm:bottom-36 sm:h-12 sm:w-64" />
            <div className="absolute bottom-0 left-1/2 h-36 w-5 -translate-x-1/2 bg-[#d8a934] sm:h-44" />
            <div className="absolute bottom-16 left-1/2 z-10 grid h-20 w-20 -translate-x-1/2 place-items-center rounded-full border-4 border-[var(--ink)] bg-[var(--lime)] text-[var(--ink)] sm:bottom-20 sm:h-24 sm:w-24">
              <HeartHandshake className="h-10 w-10 sm:h-12 sm:w-12" strokeWidth={2.5} />
            </div>
          </div>
          <div className="absolute bottom-7 left-6 right-6 flex items-end justify-between gap-4 sm:bottom-9 sm:left-9 sm:right-9">
            <div className="rounded-full bg-[var(--ink)] px-3 py-1.5">
              <p className="text-xs font-bold text-[var(--muted)]">A little help, right nearby</p>
              <p className="mt-1 text-xl font-bold text-[var(--cream)] sm:text-2xl">Warmth is better shared.</p>
            </div>
            <ArrowDownRight className="h-7 w-7 shrink-0 text-[var(--lime)]" />
          </div>
        </div>
      </section>

      <section
        aria-label="AWS architecture"
        className="mx-auto mb-8 max-w-7xl px-4 sm:px-8"
      >
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4 sm:flex sm:items-center sm:justify-between sm:gap-6 sm:p-5">
          <div className="sm:max-w-xs">
            <p className="text-sm font-extrabold text-[var(--cream)]">Powered by AWS</p>
            <p className="mt-1 text-xs text-[var(--muted)]">Winter relief dispatch · ap-south-1</p>
          </div>
          <p className="mt-3 text-xs leading-6 text-[var(--muted)] sm:mt-0 sm:text-right">
            Amplify · API Gateway · Cognito · Lambda · DynamoDB TransactWriteItems · S3 · SQS/SNS · EventBridge
          </p>
        </div>
      </section>
    </main>
  );
}
