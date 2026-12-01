import React, { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';

interface ChatMessageBubbleProps {
  text: string;
  role: 'assistant' | 'user';
}

function renderInlineMarkdown(
  line: string,
  textColor: string,
  boldColor: string
): React.ReactNode {
  // Matches **bold**, *italic*, or `code`
  const tokenRegex = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  const parts = line.split(tokenRegex);

  return parts.map((segment, idx) => {
    if (segment.startsWith('**') && segment.endsWith('**') && segment.length >= 4) {
      return (
        <Text key={idx} style={{ fontWeight: '700', color: boldColor }}>
          {segment.slice(2, -2)}
        </Text>
      );
    }
    if (segment.startsWith('*') && segment.endsWith('*') && segment.length >= 2) {
      return (
        <Text key={idx} style={{ fontStyle: 'italic', color: textColor }}>
          {segment.slice(1, -1)}
        </Text>
      );
    }
    if (segment.startsWith('`') && segment.endsWith('`') && segment.length >= 2) {
      return (
        <Text
          key={idx}
          style={{
            fontFamily: 'monospace',
            backgroundColor: 'rgba(0,0,0,0.06)',
            paddingHorizontal: 4,
            borderRadius: 3,
            color: boldColor,
          }}
        >
          {segment.slice(1, -1)}
        </Text>
      );
    }
    return (
      <Text key={idx} style={{ color: textColor }}>
        {segment}
      </Text>
    );
  });
}

export function ChatMessageBubble({ text, role }: ChatMessageBubbleProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const isUser = role === 'user';

  const lines = useMemo(() => {
    return text.trim().split(/\r?\n/);
  }, [text]);

  const textColor = isUser ? colors.textInverse : colors.text;
  const boldColor = isUser ? colors.textInverse : colors.primaryDark;

  return (
    <View style={[styles.row, isUser && styles.userRow]}>
      <View style={[styles.bubble, isUser ? styles.userBubble : styles.assistantBubble]}>
        {lines.map((rawLine, idx) => {
          const line = rawLine.trim();

          if (!line) {
            return <View key={idx} style={{ height: 6 }} />;
          }

          if (line === '---' || line === '***') {
            return <View key={idx} style={styles.hr} />;
          }

          // Headers
          if (line.startsWith('### ')) {
            return (
              <AppText
                key={idx}
                size={14}
                bold
                color={boldColor}
                style={styles.headerSpacing}
              >
                {line.substring(4).replace(/\*\*/g, '')}
              </AppText>
            );
          }
          if (line.startsWith('## ')) {
            return (
              <AppText
                key={idx}
                size={15}
                bold
                color={boldColor}
                style={styles.headerSpacing}
              >
                {line.substring(3).replace(/\*\*/g, '')}
              </AppText>
            );
          }
          if (line.startsWith('# ')) {
            return (
              <AppText
                key={idx}
                size={16}
                bold
                color={boldColor}
                style={styles.headerSpacing}
              >
                {line.substring(2).replace(/\*\*/g, '')}
              </AppText>
            );
          }

          // Bullet points (- or *)
          if (line.startsWith('- ') || line.startsWith('* ')) {
            return (
              <View key={idx} style={styles.bulletRow}>
                <AppText size={14} bold color={boldColor} style={styles.bulletDot}>
                  •
                </AppText>
                <Text style={[styles.bodyText, { color: textColor }]}>
                  {renderInlineMarkdown(line.substring(2), textColor, boldColor)}
                </Text>
              </View>
            );
          }

          // Numbered lists (1. , 2. )
          const numberedMatch = line.match(/^(\d+)\.\s+(.*)$/);
          if (numberedMatch) {
            return (
              <View key={idx} style={styles.bulletRow}>
                <AppText size={13} bold color={boldColor} style={styles.bulletDot}>
                  {numberedMatch[1]}.
                </AppText>
                <Text style={[styles.bodyText, { color: textColor }]}>
                  {renderInlineMarkdown(numberedMatch[2], textColor, boldColor)}
                </Text>
              </View>
            );
          }

          // Standard paragraph line
          return (
            <Text key={idx} style={[styles.bodyText, { color: textColor }]}>
              {renderInlineMarkdown(line, textColor, boldColor)}
            </Text>
          );
        })}
      </View>
    </View>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    row: {
      width: '100%',
      alignItems: 'flex-start',
      marginBottom: SPACING.sm,
    },
    userRow: {
      alignItems: 'flex-end',
    },
    bubble: {
      maxWidth: '88%',
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.md,
      gap: 2,
    },
    assistantBubble: {
      backgroundColor: colors.surface,
      borderBottomLeftRadius: 6,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    userBubble: {
      backgroundColor: colors.primaryDark,
      borderBottomRightRadius: 6,
    },
    bodyText: {
      fontSize: 15,
      lineHeight: 22,
    },
    bulletRow: {
      flexDirection: 'row',
      alignItems: 'flex-start',
      gap: 6,
      marginVertical: 1,
    },
    bulletDot: {
      marginTop: 1,
      lineHeight: 20,
    },
    headerSpacing: {
      marginTop: 4,
      marginBottom: 2,
    },
    hr: {
      height: 1,
      backgroundColor: colors.borderLight,
      marginVertical: 6,
    },
  });
