import { expect, test } from '@playwright/test'

test.beforeEach(async ({page}) => {
  await page.route('**/tests/fixtures/main.tsx*', route => route.fulfill({
    contentType: 'text/javascript', body: 'import "/tests/fixtures/CalculatorPreviewProbe.tsx"',
  }))
  await page.goto('/')
  await page.getByRole('switch', {name: 'Подробный расчёт'}).press('Space')
})

// allureid: 7f0906cd-a70a-474f-9306-835d814bc99f
test('Объём разделяет тысячи при наборе и сохраняет курсор у пробела и дробной части', async ({page}) => {
  // Given
  const volume = page.getByRole('textbox', {name: 'Объём', exact: true})
  const caret = () => volume.evaluate((el: HTMLInputElement) => el.selectionStart)
  await volume.focus()
  await volume.selectText()
  // When
  await volume.pressSequentially('1234')
  await expect(volume).toHaveValue('1 234')
  await volume.pressSequentially('567,05')
  // Then
  await expect(volume).toBeFocused()
  await expect(volume).toHaveValue('1 234 567,05')
  expect(await caret()).toBe(12)
  await volume.press('Home')
  await volume.press('ArrowRight')
  await volume.press('ArrowRight')
  await volume.press('Backspace')
  await expect(volume).toHaveValue('234 567,05')
  expect(await caret()).toBe(0)
  await volume.press('ArrowRight')
  await volume.press('9')
  await expect(volume).toHaveValue('2 934 567,05')
  expect(await caret()).toBe(3)
  await volume.press('ArrowLeft')
  await volume.press('ArrowLeft')
  await volume.press('Delete')
  await expect(volume).toHaveValue('234 567,05')
  expect(await caret()).toBe(1)
  await volume.fill('12 345.60')
  await expect(volume).toHaveValue('12 345.60')
  await volume.press('Tab')
  await expect(volume).toHaveValue('12 345,6')
})

// allureid: df108027-4c53-4eb2-8d45-fa67d6595f01
test('Маршрут и оценка занимают одну строку под категорией, пояснение остаётся в логистике', async ({page}) => {
  // Given
  const category = page.getByRole('combobox', {name: 'Выбор категории'})
  const route = page.getByRole('textbox', {name: 'Маршрут'})
  const estimate = page.getByRole('textbox', {name: 'Оценка', exact: true})
  const logistics = page.getByRole('region', {name: 'Логистика', exact: true})
  // When
  for (const width of [770, 530, 390]) {
    await page.setViewportSize({width, height: 1100})
    const [field, left, right] = await Promise.all([category, route, estimate].map(async locator => {
      await expect(locator).toBeVisible()
      return locator.evaluate(el => el.getBoundingClientRect().toJSON())
    }))
    // Then
    expect(Math.abs(left.top - right.top)).toBeLessThanOrEqual(1)
    expect(left.right).toBeLessThan(right.left)
    expect(left.top - field.bottom).toBeGreaterThanOrEqual(0)
    expect(left.top - field.bottom).toBeLessThan(10)
    await expect(logistics.getByRole('textbox', {name: 'Пояснение к логистике'})).toBeVisible()
  }
  await category.fill('посуда')
  await page.getByRole('option', {name: 'Посуда для кухни'}).click()
  await expect(category).toHaveValue('Посуда для кухни')
  await expect(route).toBeVisible()
  await expect(estimate).toBeVisible()
})
