import { z } from 'zod';

// docs/API.md 관계 API의 제한과 같게 둔다.
export const TITLE_MAX_LENGTH = 10;

function titleField(emptyMessage: string) {
  return z
    .string()
    .trim()
    .min(1, emptyMessage)
    .max(TITLE_MAX_LENGTH, `호칭은 ${TITLE_MAX_LENGTH}자까지 쓸 수 있어요`);
}

export const relationshipSchema = z.object({
  title_for_them: titleField('상대를 부르는 호칭을 적어 주세요'),
  title_for_me: titleField('상대가 나를 부르는 호칭을 적어 주세요'),
});

export type RelationshipForm = z.infer<typeof relationshipSchema>;

// 고르기 쉬운 호칭. 가족만이 아니라 연인, 친구도 쓸 수 있게 직접 적을 수도 있다.
export const TITLE_FOR_THEM_SUGGESTIONS = ['할머니', '할아버지', '엄마', '아빠', '자기'];
export const TITLE_FOR_ME_SUGGESTIONS = ['손자', '손녀', '아들', '딸', '자기'];
