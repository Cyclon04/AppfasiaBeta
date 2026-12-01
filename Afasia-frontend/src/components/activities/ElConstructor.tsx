import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Image,
  PanResponder,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';
import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import {
  ActivityItem,
  CategorizableItem,
  DraggableBlockConfig,
  SemanticCategoryBin,
} from '../../types/recipe';
import { resolveAssetUrl } from '../../services/api/client';
import { AudioPlayerService } from '../../services/audio/AudioPlayerService';
import { SpeechTTSService } from '../../services/audio/SpeechTTSService';
import { AppText } from '../ui/AppText';

interface ElConstructorProps {
  activity: ActivityItem;
  disabled: boolean;
  onSubmitBlocks: (isCorrect: boolean, arrangedSequence?: string[]) => void;
  onReplayStimulus?: () => void;
}

interface DropRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

function fisherYatesShuffle<T>(arr: T[]): T[] {
  const copy = [...arr];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

interface DraggableTokenProps {
  disabled: boolean;
  onTap: () => void;
  onDropAtPoint: (pageX: number, pageY: number) => boolean;
  accessibilityLabel: string;
  children: React.ReactNode;
  style?: any;
}

function DraggableToken({
  disabled,
  onTap,
  onDropAtPoint,
  accessibilityLabel,
  children,
  style,
}: DraggableTokenProps) {
  const pan = useRef(new Animated.ValueXY()).current;
  const [isDragging, setIsDragging] = useState(false);

  const onTapRef = useRef(onTap);
  onTapRef.current = onTap;
  const onDropRef = useRef(onDropAtPoint);
  onDropRef.current = onDropAtPoint;
  const disabledRef = useRef(disabled);
  disabledRef.current = disabled;

  const panResponder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => !disabledRef.current,
        onMoveShouldSetPanResponder: (_, g) =>
          !disabledRef.current && (Math.abs(g.dx) > 5 || Math.abs(g.dy) > 5),
        onPanResponderGrant: () => {
          setIsDragging(true);
        },
        onPanResponderMove: Animated.event([null, { dx: pan.x, dy: pan.y }], {
          useNativeDriver: false,
        }),
        onPanResponderRelease: (evt, gesture) => {
          setIsDragging(false);
          const movedDist = Math.hypot(gesture.dx, gesture.dy);
          if (movedDist < 8) {
            pan.setValue({ x: 0, y: 0 });
            onTapRef.current();
            return;
          }
          const dropX = gesture.moveX || evt.nativeEvent.pageX || 0;
          const dropY = gesture.moveY || evt.nativeEvent.pageY || 0;
          const accepted = onDropRef.current(dropX, dropY);
          if (!accepted) {
            Animated.spring(pan, {
              toValue: { x: 0, y: 0 },
              useNativeDriver: false,
              friction: 6,
            }).start();
          } else {
            pan.setValue({ x: 0, y: 0 });
          }
        },
        onPanResponderTerminate: () => {
          setIsDragging(false);
          Animated.spring(pan, {
            toValue: { x: 0, y: 0 },
            useNativeDriver: false,
          }).start();
        },
      }),
    [pan]
  );

  return (
    <Animated.View
      {...panResponder.panHandlers}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      style={[
        style,
        {
          transform: [{ translateX: pan.x }, { translateY: pan.y }, { scale: isDragging ? 1.06 : 1 }],
          zIndex: isDragging ? 50 : 1,
        },
      ]}
    >
      {children}
    </Animated.View>
  );
}

export function ElConstructor({
  activity,
  disabled,
  onSubmitBlocks,
  onReplayStimulus,
}: ElConstructorProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const categories = useMemo(
    () => activity.config.categories || [],
    [activity.config.categories]
  );
  const categorizableItems = useMemo(
    () => activity.config.categorizable_items || [],
    [activity.config.categorizable_items]
  );
  const rawBlocks = useMemo(
    () => activity.config.draggable_blocks || [],
    [activity.config.draggable_blocks]
  );
  const isSemanticMode = categories.length > 0 && categorizableItems.length > 0;

  // --- SEMANTIC CATEGORIZATION STATE (Levels 1-2) ---
  const [unassignedItems, setUnassignedItems] = useState<CategorizableItem[]>([]);
  const [selectedItemToClassify, setSelectedItemToClassify] =
    useState<CategorizableItem | null>(null);
  const [binsAllocation, setBinsAllocation] = useState<Record<string, CategorizableItem[]>>({});

  // --- SYNTACTIC ORDERING STATE (Levels 3-5) ---
  const [availableBlocks, setAvailableBlocks] = useState<DraggableBlockConfig[]>([]);
  const [placedBlocks, setPlacedBlocks] = useState<DraggableBlockConfig[]>([]);

  const binRefs = useRef<Record<string, View | null>>({});
  const binRects = useRef<Record<string, DropRect>>({});
  const trayRef = useRef<View | null>(null);
  const trayRect = useRef<DropRect | null>(null);

  // Reset state whenever activity changes
  useEffect(() => {
    setUnassignedItems(fisherYatesShuffle(categorizableItems));
    setSelectedItemToClassify(null);
    const initialBins: Record<string, CategorizableItem[]> = {};
    categories.forEach((cat) => {
      initialBins[cat.category_id] = [];
    });
    setBinsAllocation(initialBins);

    setAvailableBlocks(fisherYatesShuffle(rawBlocks));
    setPlacedBlocks([]);
  }, [activity.activity_id, categories, categorizableItems, rawBlocks]);

  const measureDropTargets = useCallback(() => {
    Object.entries(binRefs.current).forEach(([catId, node]) => {
      if (node && typeof node.measureInWindow === 'function') {
        node.measureInWindow((x, y, width, height) => {
          if (width > 0 && height > 0) {
            binRects.current[catId] = { x, y, width, height };
          }
        });
      }
    });
    if (trayRef.current && typeof trayRef.current.measureInWindow === 'function') {
      trayRef.current.measureInWindow((x, y, width, height) => {
        if (width > 0 && height > 0) {
          trayRect.current = { x, y, width, height };
        }
      });
    }
  }, []);

  const isPointInRect = (px: number, py: number, rect?: DropRect | null): boolean => {
    if (!rect) return false;
    const pad = 18;
    return (
      px >= rect.x - pad &&
      px <= rect.x + rect.width + pad &&
      py >= rect.y - pad &&
      py <= rect.y + rect.height + pad
    );
  };

  const handleReplayInstruction = async () => {
    onReplayStimulus?.();
    const audioUrl = activity.config.instruction_audio_url || activity.config.audio_stimulus_url;
    if (audioUrl) {
      const sound = await AudioPlayerService.playUrl(audioUrl);
      if (sound) return;
    }
    const fallbackPrompt =
      activity.config.prompt_text ||
      (isSemanticMode
        ? 'Arrastra o toca cada dibujo para llevarlo a su canasta'
        : 'Arrastra o toca las palabras para ordenar la oración');
    await SpeechTTSService.speak(fallbackPrompt);
  };

  // -------------------------------------------------------------
  // HANDLERS: SEMANTIC CATEGORIZATION
  // -------------------------------------------------------------
  const depositItemIntoBin = (item: CategorizableItem, targetCatId: string) => {
    if (disabled) return;
    const nextUnassigned = unassignedItems.filter((i) => i.item_id !== item.item_id);
    const nextAllocation = {
      ...binsAllocation,
      [targetCatId]: [...(binsAllocation[targetCatId] || []), item],
    };

    setUnassignedItems(nextUnassigned);
    setBinsAllocation(nextAllocation);
    setSelectedItemToClassify(null);

    if (nextUnassigned.length === 0) {
      const allCorrect = categorizableItems.every((ci) => {
        const expectedCatId = ci.target_category_id || ci.correct_category_id || '';
        const binItems = nextAllocation[expectedCatId] || [];
        return binItems.some((bi) => bi.item_id === ci.item_id);
      });
      const summarySeq = Object.entries(nextAllocation).flatMap(([cId, list]) =>
        list.map((entry) => `${cId}:${entry.text}`)
      );
      setTimeout(() => onSubmitBlocks(allCorrect, summarySeq), 500);
    }
  };

  const handleSelectItemForClassification = (item: CategorizableItem) => {
    if (disabled) return;
    setSelectedItemToClassify((current) =>
      current?.item_id === item.item_id ? null : item
    );
  };

  const handleDropSemanticItem = (item: CategorizableItem, px: number, py: number): boolean => {
    measureDropTargets();
    for (const cat of categories) {
      const rect = binRects.current[cat.category_id];
      if (isPointInRect(px, py, rect)) {
        depositItemIntoBin(item, cat.category_id);
        return true;
      }
    }
    return false;
  };

  const handleRemoveItemFromCategory = (catId: string, item: CategorizableItem) => {
    if (disabled) return;
    const nextBin = (binsAllocation[catId] || []).filter((i) => i.item_id !== item.item_id);
    setBinsAllocation({
      ...binsAllocation,
      [catId]: nextBin,
    });
    setUnassignedItems([...unassignedItems, item]);
  };

  // -------------------------------------------------------------
  // HANDLERS: SYNTACTIC ORDERING
  // -------------------------------------------------------------
  const placeSyntacticBlock = (block: DraggableBlockConfig) => {
    if (disabled) return;
    const newPlaced = [...placedBlocks, block];
    const newAvailable = availableBlocks.filter((b) => b.block_id !== block.block_id);
    setPlacedBlocks(newPlaced);
    setAvailableBlocks(newAvailable);

    if (newPlaced.length === rawBlocks.length) {
      const isCorrect = newPlaced.every((b, index) => b.correct_position === index + 1);
      const sequence = newPlaced.map((b) => b.text);
      setTimeout(() => onSubmitBlocks(isCorrect, sequence), 500);
    }
  };

  const handleDropSyntacticBlock = (
    block: DraggableBlockConfig,
    px: number,
    py: number
  ): boolean => {
    measureDropTargets();
    if (isPointInRect(px, py, trayRect.current)) {
      placeSyntacticBlock(block);
      return true;
    }
    return false;
  };

  const handleRemoveBlock = (block: DraggableBlockConfig) => {
    if (disabled) return;
    setPlacedBlocks(placedBlocks.filter((b) => b.block_id !== block.block_id));
    setAvailableBlocks([...availableBlocks, block]);
  };

  // -------------------------------------------------------------
  // RENDER: SEMANTIC CATEGORIZATION (Niveles 1-2)
  // -------------------------------------------------------------
  if (isSemanticMode) {
    return (
      <View style={styles.container}>
        <View style={styles.promptCard}>
          <View style={styles.promptHeader}>
            <AppText size={13} bold color={colors.primaryDark} style={styles.eyebrow}>
              CLASIFICA EN SU CANASTA
            </AppText>
            <Pressable
              style={styles.speakerBtn}
              onPress={handleReplayInstruction}
              accessibilityRole="button"
              accessibilityLabel="Escuchar instrucción"
            >
              <Ionicons name="volume-high" size={19} color={colors.primaryDark} />
            </Pressable>
          </View>
          <AppText size={19} bold color={colors.text} style={styles.promptText}>
            {selectedItemToClassify
              ? `¿Dónde va "${selectedItemToClassify.text}"? Toca su canasta`
              : 'Arrastra o toca cada tarjeta hacia su canasta'}
          </AppText>
        </View>

        <View style={styles.binsRow}>
          {categories.map((cat) => {
            const itemsInBin = binsAllocation[cat.category_id] || [];
            const catImgUrl = resolveAssetUrl(cat.image_url);
            return (
              <View
                key={cat.category_id}
                ref={(el) => {
                  binRefs.current[cat.category_id] = el;
                }}
                onLayout={measureDropTargets}
                style={styles.binFlex}
              >
                <Pressable
                  disabled={disabled || !selectedItemToClassify}
                  onPress={() =>
                    selectedItemToClassify &&
                    depositItemIntoBin(selectedItemToClassify, cat.category_id)
                  }
                  style={({ pressed }) => [
                    styles.binCard,
                    selectedItemToClassify && styles.binCardActive,
                    pressed && styles.pressed,
                  ]}
                  accessibilityRole="button"
                  accessibilityLabel={`Canasta ${cat.name || cat.label || cat.category_id}`}
                >
                  <View style={styles.binHeader}>
                    {catImgUrl ? (
                      <Image
                        source={{ uri: catImgUrl }}
                        style={styles.binIconImage}
                        resizeMode="contain"
                      />
                    ) : (
                      <Ionicons name="basket" size={26} color={colors.primaryDark} />
                    )}
                    <AppText size={16} bold color={colors.primaryDark}>
                      {cat.name || cat.label || cat.category_id}
                    </AppText>
                    <AppText size={11} color={colors.textMuted}>
                      ({itemsInBin.length} guardados)
                    </AppText>
                  </View>

                  <View style={styles.depositedList}>
                    {itemsInBin.map((item) => (
                      <Pressable
                        key={item.item_id}
                        disabled={disabled}
                        onPress={() => handleRemoveItemFromCategory(cat.category_id, item)}
                        style={styles.depositedChip}
                      >
                        <View style={styles.chipInner}>
                          <AppText size={12} bold color={colors.text}>
                            {item.text}
                          </AppText>
                          <Ionicons name="close-circle" size={14} color={colors.textMuted} />
                        </View>
                      </Pressable>
                    ))}
                  </View>
                </Pressable>
              </View>
            );
          })}
        </View>

        <View style={styles.itemsPoolContainer}>
          <AppText size={13} color={colors.textMuted} style={styles.poolTitle}>
            {unassignedItems.length > 0
              ? 'Arrastra o toca un elemento:'
              : '¡Todos clasificados!'}
          </AppText>

          <View style={styles.poolRow}>
            {unassignedItems.map((item) => {
              const isSelected = selectedItemToClassify?.item_id === item.item_id;
              const imgUrl = resolveAssetUrl(item.image_url);

              return (
                <DraggableToken
                  key={item.item_id}
                  disabled={disabled}
                  onTap={() => handleSelectItemForClassification(item)}
                  onDropAtPoint={(px, py) => handleDropSemanticItem(item, px, py)}
                  accessibilityLabel={`Elemento ${item.text}`}
                  style={[styles.itemCard, isSelected && styles.itemCardSelected]}
                >
                  {imgUrl ? (
                    <Image
                      source={{ uri: imgUrl }}
                      style={styles.itemImage}
                      resizeMode="contain"
                    />
                  ) : null}
                  <AppText
                    size={14}
                    bold
                    color={isSelected ? colors.white : colors.text}
                  >
                    {item.text}
                  </AppText>
                </DraggableToken>
              );
            })}
          </View>
        </View>
      </View>
    );
  }

  // -------------------------------------------------------------
  // RENDER: SYNTACTIC ORDERING (Niveles 3-5)
  // -------------------------------------------------------------
  return (
    <View style={styles.container}>
      <View style={styles.promptCard}>
        <View style={styles.promptHeader}>
          <AppText size={13} bold color={colors.primaryDark} style={styles.eyebrow}>
            CONSTRUYE LA ORACIÓN
          </AppText>
          <Pressable
            style={styles.speakerBtn}
            onPress={handleReplayInstruction}
            accessibilityRole="button"
            accessibilityLabel="Escuchar oración modelo"
          >
            <Ionicons name="volume-high" size={19} color={colors.primaryDark} />
          </Pressable>
        </View>
        <AppText size={19} bold color={colors.text} style={styles.promptText}>
          Arrastra o toca las palabras en el orden correcto
        </AppText>
      </View>

      <View
        ref={trayRef}
        onLayout={measureDropTargets}
        style={styles.slotsContainer}
      >
        {rawBlocks.map((_, index) => {
          const placed = placedBlocks[index];
          return (
            <Pressable
              key={index}
              disabled={disabled || !placed}
              onPress={() => placed && handleRemoveBlock(placed)}
              style={[styles.slot, placed ? styles.slotFilled : styles.slotEmpty]}
              accessibilityRole="button"
              accessibilityLabel={placed ? `Quitar ${placed.text}` : `Espacio ${index + 1}`}
            >
              {placed ? (
                <AppText size={16} bold color={colors.primaryDark}>
                  {placed.text}
                </AppText>
              ) : (
                <AppText size={14} color={colors.textMuted}>
                  {index + 1}
                </AppText>
              )}
            </Pressable>
          );
        })}
      </View>

      <View style={styles.poolContainer}>
        {availableBlocks.map((block) => (
          <DraggableToken
            key={block.block_id}
            disabled={disabled}
            onTap={() => placeSyntacticBlock(block)}
            onDropAtPoint={(px, py) => handleDropSyntacticBlock(block, px, py)}
            accessibilityLabel={`Palabra ${block.text}`}
            style={styles.blockCard}
          >
            <AppText size={18} bold color={colors.text}>
              {block.text}
            </AppText>
          </DraggableToken>
        ))}
      </View>
    </View>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    container: {
      width: '100%',
      maxWidth: 540,
      alignItems: 'center',
      gap: SPACING.lg,
    },
    promptCard: {
      width: '100%',
      padding: SPACING.md,
      alignItems: 'center',
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
      gap: 4,
    },
    promptHeader: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    speakerBtn: {
      padding: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    eyebrow: {
      letterSpacing: 1,
    },
    promptText: {
      textAlign: 'center',
    },
    binsRow: {
      flexDirection: 'row',
      gap: SPACING.md,
      width: '100%',
      justifyContent: 'center',
    },
    binFlex: {
      flex: 1,
    },
    binCard: {
      minHeight: 165,
      padding: SPACING.md,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 2,
      borderColor: colors.border,
      alignItems: 'center',
      gap: SPACING.xs,
    },
    binCardActive: {
      borderColor: colors.primary,
      backgroundColor: colors.primaryLight,
    },
    binHeader: {
      alignItems: 'center',
      gap: 2,
    },
    binIconImage: {
      width: 34,
      height: 34,
    },
    depositedList: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: 4,
      justifyContent: 'center',
      marginTop: SPACING.xs,
    },
    depositedChip: {
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    chipInner: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
    },
    itemsPoolContainer: {
      width: '100%',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    poolTitle: {
      textAlign: 'center',
    },
    poolRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
    },
    itemCard: {
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surface,
      borderWidth: 2,
      borderColor: colors.border,
      alignItems: 'center',
      gap: 4,
      minWidth: 92,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.08,
      shadowRadius: 4,
      elevation: 2,
    },
    itemCardSelected: {
      backgroundColor: colors.primary,
      borderColor: colors.primaryDark,
    },
    itemImage: {
      width: 46,
      height: 46,
    },
    slotsContainer: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.sm,
      justifyContent: 'center',
      alignItems: 'center',
      minHeight: 74,
      padding: SPACING.sm,
      backgroundColor: colors.surfaceAlt,
      borderRadius: RADIUS.lg,
      borderWidth: 1.5,
      borderColor: colors.border,
      width: '100%',
    },
    slot: {
      minWidth: 68,
      height: 50,
      paddingHorizontal: SPACING.md,
      borderRadius: RADIUS.md,
      justifyContent: 'center',
      alignItems: 'center',
    },
    slotEmpty: {
      borderWidth: 2,
      borderStyle: 'dashed',
      borderColor: colors.border,
      backgroundColor: colors.surface,
    },
    slotFilled: {
      backgroundColor: colors.primaryLight,
      borderWidth: 2,
      borderColor: colors.primary,
    },
    poolContainer: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
      marginTop: SPACING.sm,
    },
    blockCard: {
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.md,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.md,
      borderWidth: 2,
      borderColor: colors.border,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.1,
      shadowRadius: 4,
      elevation: 2,
    },
    pressed: {
      transform: [{ scale: 0.95 }],
    },
  });
