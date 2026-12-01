import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useRouter } from 'expo-router';
import React, { useEffect, useMemo, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { BottomBar } from '../components/layout/BottomBar';
import { ProfileHeader } from '../components/layout/ProfileHeader';
import { PatientFormModal } from '../components/modals/PatientFormModal';
import { TutorProfileModal } from '../components/modals/TutorProfileModal';
import { AppText } from '../components/ui/AppText';
import { SettingRow } from '../components/ui/SettingRow';

import { useAuth } from '../contexts/AuthContext';
import { ParentalRouteGuard, useParentalLock } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';
import { Patient } from '../types/auth';
import { NOTIFICATIONS_MUTED_KEY } from './NotificationScreen';

const AVATAR_ICON_MAP: Record<string, keyof typeof Ionicons.glyphMap> = {
  avatar_explorer: 'compass-outline',
  avatar_astronaut: 'planet-outline',
  avatar_forest: 'leaf-outline',
};

export default function SettingsScreen() {
  const { colors, isDark, toggleTheme } = useTheme();
  const router = useRouter();
  const { guardian, updateProfile, logout } = useAuth();
  const {
    patients,
    selectedPatient,
    selectPatient,
    createPatient,
    updatePatient,
  } = usePatient();
  const { lockParentalZone } = useParentalLock();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [notificationsOn, setNotificationsOn] = useState(true);
  const [showTutorModal, setShowTutorModal] = useState(false);
  const [showPatientModal, setShowPatientModal] = useState(false);
  const [editingPatient, setEditingPatient] = useState<Patient | null>(null);
  const [confirmDeletePatient, setConfirmDeletePatient] = useState<Patient | null>(null);
  const [isDeletingPatient, setIsDeletingPatient] = useState(false);
  const [showLogoutModal, setShowLogoutModal] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    const loadSettings = async () => {
      try {
        const mutedRaw = await AsyncStorage.getItem(NOTIFICATIONS_MUTED_KEY);
        setNotificationsOn(mutedRaw !== 'true');
      } catch {
        // Ignore storage read error
      }
    };
    void loadSettings();
  }, []);

  const handleToggleNotifications = async (enabled: boolean) => {
    setNotificationsOn(enabled);
    try {
      await AsyncStorage.setItem(
        NOTIFICATIONS_MUTED_KEY,
        enabled ? 'false' : 'true'
      );
    } catch {
      // Ignore storage error
    }
  };

  const openCreatePatient = () => {
    setEditingPatient(null);
    setShowPatientModal(true);
  };

  const openEditPatient = (patient: Patient) => {
    setEditingPatient(patient);
    setShowPatientModal(true);
  };

  const handleConfirmDeletePatient = async () => {
    if (!confirmDeletePatient) return;
    setIsDeletingPatient(true);
    try {
      const removedName = confirmDeletePatient.first_name || 'el perfil';
      await updatePatient(confirmDeletePatient.patient_id, { is_active: false });
      setConfirmDeletePatient(null);
      setStatusMessage(`Se eliminó el perfil de ${removedName}.`);
    } catch {
      setConfirmDeletePatient(null);
      setStatusMessage('No se pudo eliminar el perfil. Intenta de nuevo.');
    } finally {
      setIsDeletingPatient(false);
    }
  };

  const handleConfirmLogout = async () => {
    setShowLogoutModal(false);
    lockParentalZone();
    await logout();
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      window.location.replace('/');
    } else {
      router.replace(ROUTES.LOGIN);
    }
  };

  return (
    <ParentalRouteGuard title="Perfil Familiar" routePath="/settings">
      <SafeAreaView style={styles.safeArea}>
        <ScrollView
          contentContainerStyle={styles.content}
          showsVerticalScrollIndicator={false}
        >
          <ProfileHeader
            name={guardian?.full_name || 'Padre / Tutor'}
            avatar={require('../assets/images/avatar_generico.png')}
          />

          {statusMessage && (
            <View style={styles.statusBanner}>
              <Ionicons name="checkmark-circle" size={18} color={colors.primaryDark} />
              <AppText size={FONT_SIZE.sm} bold color={colors.text} style={{ flex: 1 }}>
                {statusMessage}
              </AppText>
              <Pressable
                onPress={() => setStatusMessage(null)}
                accessibilityLabel="Cerrar aviso"
              >
                <Ionicons name="close" size={16} color={colors.textMuted} />
              </Pressable>
            </View>
          )}

          {/* Section 1: Tutor Profile */}
          <View style={styles.card}>
            <View style={styles.cardHeaderRow}>
              <View style={styles.cardTitleGroup}>
                <Ionicons name="person-circle-outline" size={20} color={colors.primaryDark} />
                <AppText size={FONT_SIZE.lg} bold color={colors.text}>
                  Perfil del Tutor
                </AppText>
              </View>
              <Pressable
                style={styles.inlineActionBtn}
                onPress={() => setShowTutorModal(true)}
                accessibilityRole="button"
                accessibilityLabel="Editar perfil del tutor"
              >
                <Ionicons name="create-outline" size={15} color={colors.primaryDark} />
                <AppText size={12} bold color={colors.primaryDark}>
                  Editar
                </AppText>
              </Pressable>
            </View>

            <View style={styles.cardTitleDivider} />

            <View style={styles.infoList}>
              <View style={styles.infoRow}>
                <AppText size={13} color={colors.textMuted}>
                  Nombre
                </AppText>
                <AppText size={14} bold color={colors.text}>
                  {guardian?.full_name || 'Sin especificar'}
                </AppText>
              </View>
              <View style={styles.infoRow}>
                <AppText size={13} color={colors.textMuted}>
                  Correo
                </AppText>
                <AppText size={14} bold color={colors.text}>
                  {guardian?.email || 'Sin especificar'}
                </AppText>
              </View>
              <View style={styles.infoRow}>
                <AppText size={13} color={colors.textMuted}>
                  Teléfono
                </AppText>
                <AppText size={14} bold color={colors.text}>
                  {guardian?.phone || 'No registrado'}
                </AppText>
              </View>
            </View>
          </View>

          {/* Section 2: Children Profiles */}
          <View style={styles.card}>
            <View style={styles.cardHeaderRow}>
              <View style={styles.cardTitleGroup}>
                <Ionicons name="happy-outline" size={20} color={colors.primaryDark} />
                <AppText size={FONT_SIZE.lg} bold color={colors.text}>
                  Perfiles de los Niños ({patients.length})
                </AppText>
              </View>
              <Pressable
                style={styles.addDashedBtn}
                onPress={openCreatePatient}
                accessibilityRole="button"
                accessibilityLabel="Agregar perfil de niño"
              >
                <Ionicons name="add" size={15} color={colors.primaryDark} />
                <AppText size={12} bold color={colors.primaryDark}>
                  Agregar
                </AppText>
              </Pressable>
            </View>

            <View style={styles.cardTitleDivider} />

            {patients.length === 0 ? (
              <View style={styles.emptyKidsBox}>
                <AppText size={13} color={colors.textMuted} style={{ textAlign: 'center' }}>
                  Aún no hay perfiles infantiles registrados. Agrega el primero para comenzar.
                </AppText>
              </View>
            ) : (
              <View style={styles.kidsList}>
                {patients.map((child) => {
                  const isActive = child.patient_id === selectedPatient?.patient_id;
                  const avatarIcon =
                    AVATAR_ICON_MAP[child.avatar_id || 'avatar_explorer'] ||
                    'compass-outline';
                  return (
                    <View
                      key={child.patient_id}
                      style={[styles.kidRowCard, isActive && styles.kidRowCardActive]}
                    >
                      <View style={styles.kidMainRow}>
                        <View
                          style={[
                            styles.kidAvatarCircle,
                            isActive && styles.kidAvatarCircleActive,
                          ]}
                        >
                          <Ionicons
                            name={avatarIcon}
                            size={20}
                            color={isActive ? colors.textInverse : colors.primaryDark}
                          />
                        </View>

                        <View style={styles.kidInfoCol}>
                          <View style={styles.kidNameRow}>
                            <AppText size={15} bold color={colors.text}>
                              {child.first_name} {child.last_name || ''}
                            </AppText>
                            {isActive && (
                              <View style={styles.activeTag}>
                                <AppText size={11} bold color={colors.primaryDark}>
                                  Activo
                                </AppText>
                              </View>
                            )}
                          </View>
                          <AppText size={12} color={colors.textMuted}>
                            {child.age_years ? `${child.age_years} años · ` : ''}
                            Nivel {child.current_level || 1}
                          </AppText>
                        </View>
                      </View>

                      <View style={styles.kidActionsRow}>
                        {!isActive && (
                          <Pressable
                            style={styles.kidActionBtn}
                            onPress={() => void selectPatient(child.patient_id)}
                          >
                            <Ionicons
                              name="checkmark-circle-outline"
                              size={14}
                              color={colors.primaryDark}
                            />
                            <AppText size={12} bold color={colors.primaryDark}>
                              Seleccionar
                            </AppText>
                          </Pressable>
                        )}
                        <Pressable
                          style={styles.kidActionBtn}
                          onPress={() => openEditPatient(child)}
                        >
                          <Ionicons
                            name="create-outline"
                            size={14}
                            color={colors.primaryDark}
                          />
                          <AppText size={12} bold color={colors.primaryDark}>
                            Editar
                          </AppText>
                        </Pressable>
                        <Pressable
                          style={[styles.kidActionBtn, styles.kidActionBtnDanger]}
                          onPress={() => setConfirmDeletePatient(child)}
                        >
                          <Ionicons name="trash-outline" size={14} color={colors.danger} />
                          <AppText size={12} bold color={colors.danger}>
                            Eliminar
                          </AppText>
                        </Pressable>
                      </View>
                    </View>
                  );
                })}
              </View>
            )}
          </View>

          {/* Section 3: Preferences & Account */}
          <View style={styles.card}>
            <AppText size={FONT_SIZE.lg} bold color={colors.text}>
              Preferencias y Cuenta
            </AppText>
            <View style={styles.cardTitleDivider} />

            <SettingRow
              label="Resumen Familiar"
              icon={
                <Ionicons
                  name="home-outline"
                  size={18}
                  color={colors.primaryDark}
                />
              }
              showChevron
              onPress={() => router.push(ROUTES.PARENTS_HOME)}
            />

            <SettingRow
              label="Guía para Familias"
              icon={
                <Ionicons
                  name="book-outline"
                  size={18}
                  color={colors.primaryDark}
                />
              }
              showChevron
              onPress={() => router.push(ROUTES.SUPPORT)}
            />

            <SettingRow
              label="Modo oscuro"
              icon={<Ionicons name="moon-outline" size={18} color={colors.primaryDark} />}
              switchValue={isDark}
              onSwitchChange={toggleTheme}
              switchLabel={isDark ? 'ON' : 'OFF'}
            />

            <SettingRow
              label="Notificaciones"
              icon={
                <Ionicons
                  name="notifications-outline"
                  size={18}
                  color={colors.primaryDark}
                />
              }
              switchValue={notificationsOn}
              onSwitchChange={handleToggleNotifications}
              switchLabel={notificationsOn ? 'ON' : 'OFF'}
            />

            <View style={styles.cardInnerDivider} />

            <SettingRow
              label="Cerrar sesión"
              icon={<Ionicons name="log-out-outline" size={18} color={colors.danger} />}
              showChevron
              onPress={() => setShowLogoutModal(true)}
            />
          </View>
        </ScrollView>

        <TutorProfileModal
          visible={showTutorModal}
          guardian={guardian}
          onClose={() => setShowTutorModal(false)}
          onSave={async (data) => {
            const updated = await updateProfile(data);
            setStatusMessage('Perfil del tutor actualizado.');
            return updated;
          }}
        />

        <PatientFormModal
          visible={showPatientModal}
          editingPatient={editingPatient}
          onClose={() => setShowPatientModal(false)}
          onCreate={async (data) => {
            const created = await createPatient(data);
            setStatusMessage(`Perfil de ${created.first_name || 'niño'} creado.`);
            return created;
          }}
          onUpdate={async (id, data) => {
            const updated = await updatePatient(id, data);
            setStatusMessage(`Perfil de ${updated.first_name || 'niño'} actualizado.`);
            return updated;
          }}
        />

        {/* Delete Child Profile Confirmation Modal */}
        <Modal
          visible={Boolean(confirmDeletePatient)}
          transparent
          animationType="fade"
          onRequestClose={() => setConfirmDeletePatient(null)}
        >
          <View style={styles.modalBackdrop}>
            <View style={styles.modalCard}>
              <AppText size={FONT_SIZE.lg} bold color={colors.text}>
                ¿Eliminar perfil de {confirmDeletePatient?.first_name}?
              </AppText>
              <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
                El perfil dejará de mostrarse en el selector familiar.
              </AppText>
              <View style={styles.modalActions}>
                <Pressable
                  disabled={isDeletingPatient}
                  style={[styles.modalBtn, styles.modalBtnCancel]}
                  onPress={() => setConfirmDeletePatient(null)}
                >
                  <AppText size={14} bold color={colors.textMuted}>
                    Cancelar
                  </AppText>
                </Pressable>
                <Pressable
                  disabled={isDeletingPatient}
                  style={[styles.modalBtn, styles.modalBtnDanger]}
                  onPress={handleConfirmDeletePatient}
                >
                  <AppText size={14} bold color={colors.textInverse}>
                    {isDeletingPatient ? 'Eliminando...' : 'Eliminar'}
                  </AppText>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>

        {/* Cross-Platform Logout Confirmation Modal */}
        <Modal
          visible={showLogoutModal}
          transparent
          animationType="fade"
          onRequestClose={() => setShowLogoutModal(false)}
        >
          <View style={styles.modalBackdrop}>
            <View style={styles.modalCard}>
              <AppText size={FONT_SIZE.lg} bold color={colors.text}>
                ¿Cerrar sesión de tutor?
              </AppText>
              <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
                Las actividades pendientes sin conexión permanecerán guardadas en el dispositivo.
              </AppText>
              <View style={styles.modalActions}>
                <Pressable
                  style={[styles.modalBtn, styles.modalBtnCancel]}
                  onPress={() => setShowLogoutModal(false)}
                >
                  <AppText size={14} bold color={colors.textMuted}>
                    Cancelar
                  </AppText>
                </Pressable>
                <Pressable
                  style={[styles.modalBtn, styles.modalBtnDanger]}
                  onPress={handleConfirmLogout}
                >
                  <AppText size={14} bold color={colors.textInverse}>
                    Cerrar sesión
                  </AppText>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>

        <BottomBar mode="parents" activeRoute={ROUTES.PROFILE} />
      </SafeAreaView>
    </ParentalRouteGuard>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    content: {
      flexGrow: 1,
      alignItems: 'center',
      paddingHorizontal: SPACING.lg,
      paddingTop: SPACING.xl,
      paddingBottom: SPACING.xxl,
      gap: SPACING.lg,
    },
    statusBanner: {
      width: '100%',
      maxWidth: 640,
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primaryLight,
      borderWidth: 1,
      borderColor: colors.primary,
    },
    card: {
      width: '100%',
      maxWidth: 640,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      borderWidth: 1,
      borderColor: colors.border,
      paddingVertical: SPACING.lg,
      paddingHorizontal: SPACING.lg,
      gap: SPACING.md,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.07,
      shadowRadius: 12,
      elevation: 3,
    },
    cardHeaderRow: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'space-between',
      gap: SPACING.sm,
    },
    cardTitleGroup: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    inlineActionBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    addDashedBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1.5,
      borderStyle: 'dashed',
      borderColor: colors.primary,
    },
    cardTitleDivider: {
      height: 1,
      backgroundColor: colors.borderLight,
    },
    cardInnerDivider: {
      height: 1,
      backgroundColor: colors.borderLight,
      marginVertical: SPACING.xs,
    },
    infoList: {
      gap: SPACING.sm,
    },
    infoRow: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
      gap: SPACING.md,
      paddingVertical: 4,
    },
    emptyKidsBox: {
      paddingVertical: SPACING.md,
      paddingHorizontal: SPACING.sm,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surfaceAlt,
    },
    kidsList: {
      gap: SPACING.sm,
    },
    kidRowCard: {
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.borderLight,
      gap: SPACING.sm,
    },
    kidRowCardActive: {
      borderColor: colors.primary,
      backgroundColor: colors.surface,
    },
    kidMainRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
    },
    kidAvatarCircle: {
      width: 42,
      height: 42,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      alignItems: 'center',
      justifyContent: 'center',
    },
    kidAvatarCircleActive: {
      backgroundColor: colors.primary,
    },
    kidInfoCol: {
      flex: 1,
      gap: 2,
    },
    kidNameRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
      flexWrap: 'wrap',
    },
    activeTag: {
      paddingHorizontal: 8,
      paddingVertical: 2,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    kidActionsRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.xs,
    },
    kidActionBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 5,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
    },
    kidActionBtnDanger: {
      borderColor: colors.danger,
      backgroundColor: colors.surface,
    },
    modalBackdrop: {
      flex: 1,
      backgroundColor: 'rgba(0, 0, 0, 0.55)',
      justifyContent: 'center',
      alignItems: 'center',
      padding: SPACING.lg,
    },
    modalCard: {
      width: '100%',
      maxWidth: 380,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.xl,
      gap: SPACING.md,
    },
    modalActions: {
      flexDirection: 'row',
      gap: SPACING.sm,
      marginTop: SPACING.xs,
    },
    modalBtn: {
      flex: 1,
      height: 44,
      borderRadius: RADIUS.md,
      alignItems: 'center',
      justifyContent: 'center',
    },
    modalBtnCancel: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    modalBtnDanger: {
      backgroundColor: colors.danger,
    },
  });
