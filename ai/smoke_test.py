
import torch


def training_step():
    weight = torch.tensor(3.0, requires_grad=True)

    loss = weight ** 2
    loss.backward()

    gradient = weight.grad.item()

    with torch.no_grad():
        weight -= 0.1 * weight.grad

    return gradient, weight.item()


if __name__ == "__main__":
    gradient, updated_weight = training_step()

    print(f"Gradient: {gradient:.1f}")
    print(f"Updated weight: {updated_weight:.1f}")
