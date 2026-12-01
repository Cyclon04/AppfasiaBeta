export type CharacterExpression =
  | 'Static'
  | 'GoodAnswer'
  | 'BadAnswer'
  | 'Confusion'
  | 'Surprise';

export const CHARACTER_EXPRESSIONS: Record<CharacterExpression, any> = {
  Static: require('../assets/images/Static.png'),
  GoodAnswer: require('../assets/images/GoodAnswer.png'),
  BadAnswer: require('../assets/images/BadAnswer.png'),
  Confusion: require('../assets/images/Confusion.png'),
  Surprise: require('../assets/images/Surprise.png'),
};
