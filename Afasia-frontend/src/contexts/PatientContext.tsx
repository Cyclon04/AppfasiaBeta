import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Patient, PatientCreateRequest, PatientUpdateRequest } from '../types/auth';
import { patientService } from '../services/api/patientService';
import { STORAGE_KEYS } from '../services/api/client';
import { useAuth } from './AuthContext';

interface PatientContextType {
  patients: Patient[];
  selectedPatient: Patient | null;
  isLoadingPatients: boolean;
  loadPatients: () => Promise<void>;
  selectPatient: (patientId: string) => Promise<void>;
  createPatient: (data: PatientCreateRequest) => Promise<Patient>;
  updatePatient: (patientId: string, data: PatientUpdateRequest) => Promise<Patient>;
}

const PatientContext = createContext<PatientContextType | undefined>(undefined);

export const PatientProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useAuth();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
  const [isLoadingPatients, setIsLoadingPatients] = useState<boolean>(false);

  const loadPatients = useCallback(async () => {
    if (!isAuthenticated) return;
    setIsLoadingPatients(true);
    try {
      const list = await patientService.getPatients();
      setPatients(list);

      const storedPatientId = await AsyncStorage.getItem(STORAGE_KEYS.ACTIVE_PATIENT_ID);
      const match = list.find((p) => p.patient_id === storedPatientId);
      if (match) {
        setSelectedPatient(match);
      } else if (list.length > 0) {
        setSelectedPatient(list[0]);
        await AsyncStorage.setItem(STORAGE_KEYS.ACTIVE_PATIENT_ID, list[0].patient_id);
      } else {
        setSelectedPatient(null);
      }
    } catch {
      setPatients([]);
      setSelectedPatient(null);
    } finally {
      setIsLoadingPatients(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (isAuthenticated) {
      loadPatients();
    } else {
      setPatients([]);
      setSelectedPatient(null);
    }
  }, [isAuthenticated]);

  const selectPatient = async (patientId: string) => {
    const match = patients.find((p) => p.patient_id === patientId);
    if (match) {
      setSelectedPatient(match);
      await AsyncStorage.setItem(STORAGE_KEYS.ACTIVE_PATIENT_ID, patientId);
    }
  };

  const createPatient = async (data: PatientCreateRequest): Promise<Patient> => {
    setIsLoadingPatients(true);
    try {
      const created = await patientService.createPatient(data);
      setPatients((prev) => [...prev, created]);
      setSelectedPatient(created);
      await AsyncStorage.setItem(STORAGE_KEYS.ACTIVE_PATIENT_ID, created.patient_id);
      return created;
    } finally {
      setIsLoadingPatients(false);
    }
  };

  const updatePatient = async (
    patientId: string,
    data: PatientUpdateRequest
  ): Promise<Patient> => {
    setIsLoadingPatients(true);
    try {
      const updated = await patientService.updatePatient(patientId, data);
      if (data.is_active === false || updated.is_active === false) {
        const remaining = patients.filter((p) => p.patient_id !== patientId);
        setPatients(remaining);
        if (selectedPatient?.patient_id === patientId) {
          const nextActive = remaining[0] || null;
          setSelectedPatient(nextActive);
          if (nextActive) {
            await AsyncStorage.setItem(STORAGE_KEYS.ACTIVE_PATIENT_ID, nextActive.patient_id);
          } else {
            await AsyncStorage.removeItem(STORAGE_KEYS.ACTIVE_PATIENT_ID);
          }
        }
      } else {
        setPatients((prev) => prev.map((p) => (p.patient_id === patientId ? updated : p)));
        if (selectedPatient?.patient_id === patientId) {
          setSelectedPatient(updated);
        }
      }
      return updated;
    } finally {
      setIsLoadingPatients(false);
    }
  };

  return (
    <PatientContext.Provider
      value={{
        patients,
        selectedPatient,
        isLoadingPatients,
        loadPatients,
        selectPatient,
        createPatient,
        updatePatient,
      }}
    >
      {children}
    </PatientContext.Provider>
  );
};

export const usePatient = (): PatientContextType => {
  const context = useContext(PatientContext);
  if (!context) {
    throw new Error('usePatient must be used within a PatientProvider');
  }
  return context;
};
