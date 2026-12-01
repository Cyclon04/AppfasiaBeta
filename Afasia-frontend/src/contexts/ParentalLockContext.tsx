import { usePathname, useRouter } from 'expo-router';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { ParentalGateModal } from '../components/modals/ParentalGateModal';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { useAuth } from './AuthContext';

interface ParentalLockContextType {
  isParentalUnlocked: boolean;
  unlockParentalZone: () => void;
  lockParentalZone: () => void;
}

const ParentalLockContext = createContext<ParentalLockContextType>({
  isParentalUnlocked: false,
  unlockParentalZone: () => {},
  lockParentalZone: () => {},
});

export const ParentalLockProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated } = useAuth();
  const [isParentalUnlocked, setIsParentalUnlocked] = useState(false);

  const unlockParentalZone = useCallback(() => setIsParentalUnlocked(true), []);
  const lockParentalZone = useCallback(() => setIsParentalUnlocked(false), []);

  useEffect(() => {
    if (!isAuthenticated) {
      setIsParentalUnlocked(false);
    }
  }, [isAuthenticated]);

  const value = useMemo(
    () => ({
      isParentalUnlocked,
      unlockParentalZone,
      lockParentalZone,
    }),
    [isParentalUnlocked, unlockParentalZone, lockParentalZone]
  );

  return (
    <ParentalLockContext.Provider value={value}>
      {children}
    </ParentalLockContext.Provider>
  );
};

export const useParentalLock = (): ParentalLockContextType =>
  useContext(ParentalLockContext);

const PUBLIC_ROUTES = new Set(['/', '/index', '/register', '/login']);

/**
 * Protects adult/clinical routes against direct URL navigation on Web or deep links
 * until an adult authenticates via guardian password or native biometrics.
 */
export const ParentalRouteGuard: React.FC<{
  children: React.ReactNode;
  title?: string;
  routePath?: string;
}> = ({ children, title = 'Zona Protegida para Adultos', routePath }) => {
  const { isParentalUnlocked, unlockParentalZone } = useParentalLock();
  const { isAuthenticated, isLoading } = useAuth();
  const { colors } = useTheme();
  const router = useRouter();
  const currentPath = usePathname();

  // If the user is unauthenticated or on public routes, do not display the parental gate modal.
  if (!isAuthenticated || isLoading || PUBLIC_ROUTES.has(currentPath)) {
    return null;
  }

  // If this guard specifies a routePath and the route is currently inactive in the navigation stack,
  // do not render the modal overlay into document.body/portal.
  if (routePath && currentPath !== routePath) {
    return null;
  }

  if (!isParentalUnlocked) {
    return (
      <View style={[styles.guardContainer, { backgroundColor: colors.background }]}>
        <ParentalGateModal
          visible={true}
          title={title}
          onSuccess={() => {
            unlockParentalZone();
          }}
          onCancel={() => {
            router.replace(ROUTES.HOME);
          }}
        />
      </View>
    );
  }

  return <>{children}</>;
};

const styles = StyleSheet.create({
  guardContainer: {
    flex: 1,
  },
});
