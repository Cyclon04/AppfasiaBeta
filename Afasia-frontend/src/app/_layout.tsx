import { Ionicons } from '@expo/vector-icons';
import { useFonts } from 'expo-font';
import { Stack, usePathname, useRouter } from 'expo-router';
import React, { useEffect } from 'react';
import { AuthProvider, useAuth } from '../contexts/AuthContext';
import { ParentalLockProvider } from '../contexts/ParentalLockContext';
import { PatientProvider } from '../contexts/PatientContext';
import { ThemeProvider } from '../hooks/useTheme';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';

const PUBLIC_PATHS = new Set(['/', '/index', '/register']);

function AuthRouteGuard({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated && !PUBLIC_PATHS.has(pathname)) {
      router.replace('/');
    }
  }, [isAuthenticated, isLoading, pathname, router]);

  return <>{children}</>;
}

export default function RootLayout() {
  useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    OfflineSyncManager.registerAutoSync();
    void OfflineSyncManager.flushAllPending();
  }, []);

  return (
    <ThemeProvider initialScheme="light">
      <AuthProvider>
        <PatientProvider>
          <ParentalLockProvider>
            <AuthRouteGuard>
              <Stack screenOptions={{ headerShown: false }}>
                <Stack.Screen name="index" />
                <Stack.Screen name="register" />
                <Stack.Screen name="homeKids" />
                <Stack.Screen name="homeParentsMode" />
                <Stack.Screen name="game" />
                <Stack.Screen name="sessionRunner" options={{ gestureEnabled: false }} />
                <Stack.Screen name="sessionSummary" options={{ gestureEnabled: false }} />
                <Stack.Screen name="notification" />
                <Stack.Screen name="achievements" />
                <Stack.Screen name="rewards" />
                <Stack.Screen name="support" />
                <Stack.Screen name="chatbot" />
                <Stack.Screen name="settings" />
                <Stack.Screen name="backendConsole" />
              </Stack>
            </AuthRouteGuard>
          </ParentalLockProvider>
        </PatientProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
