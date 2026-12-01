import { Href } from 'expo-router';

export const ROUTES = {
  LOGIN: '/' as Href & '/',
  REGISTER: '/register' as Href & '/register',
  HOME: '/homeKids' as Href & '/homeKids',
  PARENTS_HOME: '/homeParentsMode' as Href & '/homeParentsMode',
  GAME: '/game' as Href & '/game',
  SESSION_RUNNER: '/sessionRunner' as Href & '/sessionRunner',
  SESSION_SUMMARY: '/sessionSummary' as Href & '/sessionSummary',
  BACKEND_CONSOLE: '/backendConsole' as Href & '/backendConsole',
  NOTIFICATIONS: '/notification' as Href & '/notification',
  ACHIEVEMENTS: '/achievements' as Href & '/achievements',
  REWARDS: '/rewards' as Href & '/rewards',
  SUPPORT: '/support' as Href & '/support',
  CHATBOT: '/chatbot' as Href & '/chatbot',
  PROFILE: '/settings' as Href & '/settings',
} as const satisfies Record<string, Href>;