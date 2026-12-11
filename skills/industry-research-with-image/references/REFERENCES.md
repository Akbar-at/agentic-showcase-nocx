# Blog Writing References

## Blog Structure Templates

### Template 1: Technology Product Blog

```markdown
# [Title]

## What is [Product/Technology]?

[Brief introduction - 1-2 paragraphs]

## Core Features

### Feature 1
[Description]

### Feature 2
[Description]

### Feature 3
[Description]

![Feature illustration](./pic/feature-name.png)

## Advantages

- Advantage 1
- Advantage 2
- Advantage 3

## Application Scenarios

### Scenario 1
[Description]

### Scenario 2
[Description]

## Future Outlook

[Trends and predictions]

## Conclusion

[Summary and call-to-action]
```

### Template 2: Tutorial/How-To Blog

```markdown
# [Tutorial Title]

## Introduction

[What this tutorial covers]

## Prerequisites

- Item 1
- Item 2

![Concept illustration](./pic/concept.png)

## Step 1: [First Step]

[Instructions]

## Step 2: [Second Step]

[Instructions]

![Workflow diagram](./pic/flowchart.png)

## Step 3: [Third Step]

[Instructions]

## Best Practices

- Tip 1
- Tip 2

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Issue 1 | Fix 1 |

## Conclusion

[Summary and next steps]
```

## Image Placement Guidelines

| Blog Section | Image Type | Recommended Size |
|--------------|------------|-----------------|
| Hero/Intro | Hero banner | 1200x630 |
| Concept explain | Diagram | 800x600 |
| Feature showcase | Screenshot | 1024x768 |
| Flow/Process | Flowchart | 1200x800 |
| Summary | Icon set | 600x400 |

## Image Filename Conventions

Use descriptive, lowercase filenames with hyphens:

- `concept-overview.png`
- `feature-workflow.png`
- `architecture-diagram.png`
- `user-flowchart.png`
- `future-vision.png`

## Image Prompt Engineering

### For Conceptual Illustrations
```
"A professional illustration of [concept], featuring [key elements],
modern minimalist style, blue and white color palette, clean design"
```

### For Technical Diagrams
```
"A clear technical diagram showing [system/process],
labeled components, professional presentation style,
light background, vector art style"
```

### For Hero Images
```
"A stunning hero image of [topic], dynamic composition,
professional lighting, high quality, suitable for blog header"
```

## Subagent Task Templates

### Writer Agent Task
```
Write a comprehensive blog post about [topic] with the following structure:
1. Introduction and overview
2. Core concepts/features
3. Advantages and benefits
4. Application scenarios
5. Future outlook
6. Conclusion

Write in [language] with a [tone] tone.
Output language: [language]
```

### Image Generator Agent Task
```
Generate an image for a blog about [topic].
Description: [Visual description of what should be depicted]
Style: [modern/minimalist/professional/cartoon/etc.]
```

## Quality Checklist

- [ ] Blog has clear structure with headings
- [ ] Introduction hooks reader
- [ ] Each section has substantial content
- [ ] Images are relevant to content
- [ ] Image filenames are descriptive
- [ ] Images placed at logical breakpoints
- [ ] Alt text describes image content
- [ ] Conclusion provides summary and next steps
