import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp";

/** Six boxes for the pickup and delivery verification codes. */
export function CodeInput({
  value,
  onChange,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
}) {
  return (
    <InputOTP
      maxLength={6}
      value={value}
      onChange={onChange}
      inputMode="numeric"
      pattern="^[0-9]*$"
      aria-label={label}
      containerClassName="w-full"
    >
      <InputOTPGroup className="w-full gap-2">
        {[0, 1, 2, 3, 4, 5].map((index) => (
          <InputOTPSlot
            key={index}
            index={index}
            className="h-13 flex-1 rounded-lg border bg-background font-display text-xl font-semibold first:rounded-l-xl last:rounded-r-xl"
          />
        ))}
      </InputOTPGroup>
    </InputOTP>
  );
}
