import { characters } from "./characters";
import { chats } from "./chats";
import { daysAgo } from "@/mocks/utils";

// Pick 6 characters as favorites
export const bookmarkedCharacters = characters.slice(0, 6).map((c, i) => ({
  ...c,
  bookmarked_at: daysAgo(i * 2 + 1),
}));

// Pick 4 chats as bookmarked sessions
export const bookmarkedSessions = chats.slice(0, 4).map((c, i) => ({
  ...c,
  bookmarked_at: daysAgo(i * 3 + 1),
}));
