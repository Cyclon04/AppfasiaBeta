import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  Guardian,
  GuardianUpdateRequest,
  LoginRequest,
  RegisterRequest,
} from '../types/auth';
import { authService } from '../services/api/authService';
import { setUnauthorizedHandler } from '../services/api/client';

interface AuthContextType {
  guardian: Guardian | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (data: LoginRequest) => Promise<void>;
  register: (data: RegisterRequest) => Promise<void>;
  updateProfile: (data: GuardianUpdateRequest) => Promise<Guardian>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [guardian, setGuardian] = useState<Guardian | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshProfile = async () => {
    try {
      const profile = await authService.getMe();
      setGuardian(profile);
    } catch {
      // If token expired or invalid, reset auth state
      setGuardian(null);
      setToken(null);
      await authService.logout();
    }
  };

  const logout = useCallback(async () => {
    await authService.logout();
    setToken(null);
    setGuardian(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      void logout();
    });
    return () => {
      setUnauthorizedHandler(null);
    };
  }, [logout]);

  useEffect(() => {
    const initAuth = async () => {
      try {
        const storedToken = await authService.getStoredToken();
        if (storedToken) {
          setToken(storedToken);
          const profile = await authService.getMe();
          setGuardian(profile);
        }
      } catch {
        setGuardian(null);
        setToken(null);
        await authService.logout();
      } finally {
        setIsLoading(false);
      }
    };

    initAuth();
  }, []);

  const login = async (data: LoginRequest) => {
    setIsLoading(true);
    try {
      const response = await authService.login(data);
      setToken(response.access_token);
      const profile = await authService.getMe();
      setGuardian(profile);
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (data: RegisterRequest) => {
    setIsLoading(true);
    try {
      const response = await authService.register(data);
      setToken(response.access_token);
      const profile = await authService.getMe();
      setGuardian(profile);
    } finally {
      setIsLoading(false);
    }
  };

  const updateProfile = async (data: GuardianUpdateRequest): Promise<Guardian> => {
    const updated = await authService.updateProfile(data);
    setGuardian(updated);
    return updated;
  };

  return (
    <AuthContext.Provider
      value={{
        guardian,
        token,
        isLoading,
        isAuthenticated: !!token && !!guardian,
        login,
        register,
        updateProfile,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
