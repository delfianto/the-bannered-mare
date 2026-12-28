import type { InjectionKey } from "vue";

export const jsonParameterValidationKey: InjectionKey<(id: string, invalid: boolean) => void> =
  Symbol("jsonParameterValidation");
