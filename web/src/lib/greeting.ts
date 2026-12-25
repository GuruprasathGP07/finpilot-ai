/** Time-of-day greeting and date formatting in the shop's configured timezone. */

export function getGreetingForHour(hour24: number): string {
  const h = ((Math.floor(hour24) % 24) + 24) % 24;
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export function getHourInTimezone(isoTimestamp: string | Date, timeZone: string): number {
  const dt = typeof isoTimestamp === "string" ? new Date(isoTimestamp) : isoTimestamp;
  if (Number.isNaN(dt.getTime())) {
    return 12;
  }
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      hour: "numeric",
      hour12: false,
      timeZone,
    }).formatToParts(dt);
    const hourPart = parts.find((p) => p.type === "hour")?.value;
    const parsed = Number(hourPart);
    return Number.isNaN(parsed) ? 12 : parsed % 24;
  } catch {
    return dt.getHours();
  }
}

export function getGreetingInTimezone(isoTimestamp: string | Date, timeZone: string): string {
  return getGreetingForHour(getHourInTimezone(isoTimestamp, timeZone));
}

export function formatLongDateInTimezone(isoTimestamp: string | Date, timeZone: string): string {
  const dt = typeof isoTimestamp === "string" ? new Date(isoTimestamp) : isoTimestamp;
  if (Number.isNaN(dt.getTime())) {
    return "";
  }
  try {
    return new Intl.DateTimeFormat("en-IN", {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone,
    }).format(dt);
  } catch {
    return dt.toDateString();
  }
}
